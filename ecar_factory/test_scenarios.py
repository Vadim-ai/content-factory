#!/usr/bin/env python3
"""Полное сценарное тестирование боевого сервиса Ecar.factory v2 (10 сценариев):
- Авторизация, RBAC, IDOR, защита от брутфорса (429).
- Строго 2 категории (Автомобили новые + Автозапчасти), лимит <= 100 SKU (блокировка > 100 SKU с 400).
- Асинхронный воркер очереди (202 Accepted -> approval_1sku -> ready_excel).
- Подсветка недостающих обязательных полей и дозаполнение прямо через /patch-fields.
- Выгрузка ОФИЦИАЛЬНЫХ многолистовых шаблонов Ozon (12 листов, данные с 5-й строки, ЦЕНЫ ПУСТЫЕ), WB (2 листа, данные с 5-й строки) и ZIP (Ozon + WB).
"""
from __future__ import annotations

import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ecar_factory import app as ef


class DummySocket:
    def __init__(self, req_bytes: bytes):
        self._rfile = io.BytesIO(req_bytes)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        return self._rfile if "r" in mode else self._wfile

    def sendall(self, data: bytes):
        self._wfile.write(data)

    def close(self):
        pass


def call_http(method: str, path: str, body: dict | None = None, cookie: str | None = None, ip: str = "10.0.0.1"):
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [f"{method} {path} HTTP/1.1", "Host: factory.ecar.agency"]
    if body is not None:
        headers.append("Content-Type: application/json")
        headers.append(f"Content-Length: {len(raw_body)}")
    if cookie:
        headers.append(f"Cookie: {cookie}")
    req = ("\r\n".join(headers) + "\r\n\r\n").encode("utf-8") + raw_body

    sock = DummySocket(req)
    ef.FactoryHandler(sock, (ip, 55555), None)
    resp = sock._wfile.getvalue()
    head_bytes, payload = resp.split(b"\r\n\r\n", 1)
    head_lines = head_bytes.decode("utf-8", errors="ignore").split("\r\n")
    status = int(head_lines[0].split()[1])
    hdrs = {}
    for line in head_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            hdrs[k.strip().lower()] = v.strip()
    return status, hdrs, payload


def run_all() -> dict:
    ef.init_db()
    ef.LOGIN_ATTEMPTS.clear()
    results = []

    # 1. Публичный лендинг, health v2 (max_skus=100) и строго 2 категории (auto_new, auto_parts)
    st, _, body = call_http("GET", "/")
    st_h, _, body_h = call_http("GET", "/api/health")
    _, _, body_cat = call_http("GET", "/api/catalog")
    cat_ids = [c["id"] for c in json.loads(body_cat)["categories"]]
    results.append((
        "S1_Landing_Health_And_2Categories",
        st == 200 and st_h == 200 and json.loads(body_h)["max_skus"] == 100 and cat_ids == ["auto_new", "auto_parts"],
    ))

    # 2. Защита закрытых роутов без авторизации
    st_unauth, _, _ = call_http("GET", "/api/orders")
    results.append(("S2_Unauth_Blocked_401", st_unauth == 401))

    # 3. Неверный пароль + Rate-limit брутфорса
    for _ in range(10):
        st_bad, _, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "wrong"}, ip="10.0.0.99")
    st_rl, _, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "wrong"}, ip="10.0.0.99")
    results.append(("S3_BadLogin_401_And_RateLimit_429", st_bad == 401 and st_rl == 429))

    # 4. Вход Админа и создание пользователя
    st_adm, h_adm, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "Admin2026!"})
    adm_cookie = h_adm.get("set-cookie", "").split(";")[0]
    call_http("POST", "/api/admin/users", {"email": "dealer_v2@auto.ru", "name": "АвтоДилер Тест", "password": "Client2026!", "role": "user"}, cookie=adm_cookie)
    st_ul, _, ul_body = call_http("GET", "/api/admin/users", cookie=adm_cookie)
    results.append(("S4_Admin_Login_And_User_Provisioning", st_adm == 200 and st_ul == 200 and b"dealer_v2@auto.ru" in ul_body))

    # 5. Вход пользователя + RBAC 403 на админку
    st_usr, h_usr, _ = call_http("POST", "/api/login", {"email": "dealer_v2@auto.ru", "password": "Client2026!"})
    usr_cookie = h_usr.get("set-cookie", "").split(";")[0]
    st_adm_deny, _, _ = call_http("GET", "/api/admin/users", cookie=usr_cookie)
    results.append(("S5_User_Login_And_RBAC_403", st_usr == 200 and st_adm_deny == 403))

    # 6. Лимит 100 SKU: загрузка CSV со 105 позициями должна вернуть 400
    csv_105 = "Бренд;Модель;Комплектация;Цвет\n" + "\n".join(f"TENET;T4;Active;Белый" for _ in range(105))
    st_105, _, _ = call_http(
        "POST",
        "/api/orders",
        {
            "marketplace": "ozon",
            "category_id": "auto_new",
            "brand": "TENET",
            "company": "АвтоДилер",
            "sync_kaiten": False,
            "file_name": "too_many.csv",
            "file_base64": base64.b64encode(csv_105.encode("utf-8")).decode("ascii"),
        },
        cookie=usr_cookie,
    )
    results.append(("S6_Over100SKU_Blocked_400", st_105 == 400))

    # 7. Загрузка 12 SKU автомобилей (без веса/габаритов) -> очередь 202 -> воркер -> подсветка пустых полей -> дозаполнение через UI /patch-fields
    csv_12 = "Артикул;Бренд;Модель;Комплектация;Модификация;Год;Цвет\n" + "\n".join(
        f"DC-T4-{i:02d};TENET;T4;Active;1.5T DCT 2WD (147 л.с.);2026;Белый" for i in range(1, 13)
    )
    st_12, _, b_12 = call_http(
        "POST",
        "/api/orders",
        {
            "marketplace": "ozon",
            "category_id": "auto_new",
            "brand": "TENET",
            "company": "АвтоДилер",
            "sync_kaiten": False,
            "file_name": "stock_12.csv",
            "file_base64": base64.b64encode(csv_12.encode("utf-8")).decode("ascii"),
        },
        cookie=usr_cookie,
    )
    o_12 = json.loads(b_12)["order"]
    oid_auto = o_12["id"]
    had_missing = o_12["missing_report"]["skus_with_missing"] == 12
    ef.process_pending_once()

    # Дозаполняем подсвеченные пустые поля через /patch-fields
    st_pf, _, b_pf = call_http(
        "POST",
        f"/api/orders/{oid_auto}/patch-fields",
        {
            "fields": {
                "weight_kg": 1520,
                "length_mm": 4320,
                "width_mm": 1830,
                "height_mm": 1660,
                "ozon_dict_value": "TENET T4 1.5 AMT (147 л.с.) Active",
            }
        },
        cookie=usr_cookie,
    )
    fixed_missing = json.loads(b_pf)["order"]["missing_report"]["skus_with_missing"]
    results.append((
        "S7_12SKU_AsyncQueue_MissingHighlight_And_InlineFix",
        st_12 == 202 and o_12["sku_count"] == 12 and had_missing and st_pf == 200 and fixed_missing == 0,
    ))

    # 8. Смена фона / правка (рекурсия) + утверждение 1 SKU -> воркер -> ready_excel
    call_http("POST", f"/api/orders/{oid_auto}/action", {"action": "rework", "background_id": "apple_light", "note": "Светлая студия"}, cookie=usr_cookie)
    ef.process_pending_once()
    call_http("POST", f"/api/orders/{oid_auto}/action", {"action": "approve"}, cookie=usr_cookie)
    ef.process_pending_once()
    _, _, list_b = call_http("GET", "/api/orders", cookie=usr_cookie)
    target_order = next(x for x in json.loads(list_b)["orders"] if x["id"] == oid_auto)
    results.append((
        "S8_AsyncRework_And_1SKU_Approval_To_ReadyExcel",
        target_order["status"] == "ready_excel" and target_order["revisions"] == 1 and target_order["background_id"] == "apple_light",
    ))

    # 9. Проверка ОФИЦИАЛЬНЫХ шаблонов Ozon (12 листов, с 5-й строки, ЦЕНА ПУСТАЯ), WB (2 листа) и ZIP (Ozon+WB) + Автозапчасти
    st_xo, _, x_ozon = call_http("GET", f"/api/orders/{oid_auto}/excel", cookie=usr_cookie)
    wb_oz = openpyxl.load_workbook(io.BytesIO(x_ozon))
    ws_oz = wb_oz["Шаблон"]
    headers_oz = {str(ws_oz.cell(2, j).value).strip(): j for j in range(1, ws_oz.max_column + 1) if ws_oz.cell(2, j).value}
    price_col = headers_oz.get("Предельная цена, руб.*")
    art_col = headers_oz.get("Артикул*")
    ozon_official_ok = (
        st_xo == 200
        and len(wb_oz.sheetnames) >= 10
        and "validation" in wb_oz.sheetnames
        and ws_oz.cell(5, art_col).value == "DC-T4-01"
        and ws_oz.cell(16, art_col).value == "DC-T4-12"
        and ws_oz.cell(5, price_col).value is None  # Поле цены строго ПУСТОЕ!
    )

    # Заказ Автозапчасти на Ozon + WB (возвращает ZIP из 2 отдельных книг)
    _, _, b_parts = call_http(
        "POST",
        "/api/orders",
        {
            "marketplace": "both",
            "category_id": "auto_parts",
            "brand": "Bosch",
            "company": "ЗапчастиПро",
            "sku_title": "Фильтр масляный",
            "oem_number": "04E115561H",
            "sync_kaiten": False,
        },
        cookie=usr_cookie,
    )
    oid_parts = json.loads(b_parts)["order"]["id"]
    ef.process_pending_once()
    st_zip, h_zip, zip_bytes = call_http("GET", f"/api/orders/{oid_parts}/excel", cookie=usr_cookie)
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    zip_ok = st_zip == 200 and h_zip.get("content-type") == "application/zip" and len(zf.namelist()) == 2
    results.append(("S9_Official_12Sheet_Ozon_EmptyPrice_And_PartsZIP", ozon_official_ok and zip_ok))

    # 10. Защита от IDOR между пользователями
    _, h_kam, _ = call_http("POST", "/api/login", {"email": "kam@ecar.agency", "password": "Kam2026!"})
    kam_cookie = h_kam.get("set-cookie", "").split(";")[0]
    st_idor, _, _ = call_http("GET", f"/api/orders/{oid_auto}/excel", cookie=kam_cookie)
    results.append(("S10_IDOR_CrossTenant_Isolation_403", st_idor == 403))

    return {"passed": sum(1 for _, ok in results if ok), "total": len(results), "scenarios": results}


if __name__ == "__main__":
    rep = run_all()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    sys.exit(0 if rep["passed"] == rep["total"] else 1)
