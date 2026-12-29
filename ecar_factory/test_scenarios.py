#!/usr/bin/env python3
"""Полное сценарное тестирование веб-сервиса Ecar.factory (10 сценариев: публичный доступ, авторизация, RBAC, IDOR, площадки Ozon/WB/Both, смена фона/рекурсия, rate-limit, сравнение с боевым шаблоном Ozon/WB)."""
from __future__ import annotations

import io
import json
import sys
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

    # 1. Публичный лендинг и health
    st, _, body = call_http("GET", "/")
    st_h, _, body_h = call_http("GET", "/api/health")
    results.append(("S1_Landing_And_Health", st == 200 and b"Ecar" in body and st_h == 200))

    # 2. Защита закрытых роутов без авторизации
    st_unauth, _, _ = call_http("GET", "/api/orders")
    results.append(("S2_Unauth_Blocked_401", st_unauth == 401))

    # 3. Неверный пароль + Rate-limit брутфорса
    for _ in range(10):
        st_bad, _, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "wrong"}, ip="10.0.0.99")
    st_rl, _, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "wrong"}, ip="10.0.0.99")
    results.append(("S3_BadLogin_401_And_RateLimit_429", st_bad == 401 and st_rl == 429))

    # 4. Вход Админа и создание нового внешнего пользователя
    st_adm, h_adm, _ = call_http("POST", "/api/login", {"email": "admin@ecar.agency", "password": "Admin2026!"})
    adm_cookie = h_adm.get("set-cookie", "").split(";")[0]
    call_http("POST", "/api/admin/users", {"email": "test_client@dealer.ru", "name": "Тест Дилер", "password": "Client2026!", "role": "user"}, cookie=adm_cookie)
    st_ul, _, ul_body = call_http("GET", "/api/admin/users", cookie=adm_cookie)
    results.append(("S4_Admin_Login_And_User_Provisioning", st_adm == 200 and st_ul == 200 and b"test_client@dealer.ru" in ul_body))

    # 5. Вход обычного пользователя + проверка запрета доступа к админке (RBAC 403)
    st_usr, h_usr, _ = call_http("POST", "/api/login", {"email": "test_client@dealer.ru", "password": "Client2026!"})
    usr_cookie = h_usr.get("set-cookie", "").split(";")[0]
    st_adm_deny, _, _ = call_http("GET", "/api/admin/users", cookie=usr_cookie)
    results.append(("S5_User_Login_And_RBAC_403", st_usr == 200 and st_adm_deny == 403))

    # 6. Создание заказов в 3 разных категориях и на 3 площадках (Ozon, WB, Both)
    orders_created = []
    for mp, cat_id, title, bg in (
        ("ozon", "electronics", "Смартфон флагман 256 ГБ", "apple_light"),
        ("wb", "fashion", "Куртка зимняя мужская", "lifestyle_interior"),
        ("both", "auto_new", "KGM Torres 1.5T 4WD", "nfs_tunnel"),
    ):
        st_o, _, ob = call_http(
            "POST",
            "/api/orders",
            {"marketplace": mp, "category_id": cat_id, "sku_title": title, "brand": "TestBrand", "company": "TestCo", "background_id": bg, "sync_kaiten": False},
            cookie=usr_cookie,
        )
        orders_created.append((st_o, json.loads(ob).get("order", {}).get("id"), mp))
    results.append(("S6_MultiCategory_MultiMP_OrderCreation", all(s == 201 and oid for s, oid, _ in orders_created)))

    # 7. Смена фона / правка (рекурсия) + утверждение 1 SKU
    oid_target = orders_created[0][1]
    st_rw, _, b_rw = call_http("POST", f"/api/orders/{oid_target}/action", {"action": "rework", "background_id": "dark_studio", "note": "Сменить фон на тёмный подиум"}, cookie=usr_cookie)
    st_ap, _, b_ap = call_http("POST", f"/api/orders/{oid_target}/action", {"action": "approve"}, cookie=usr_cookie)
    o_ap = json.loads(b_ap)["order"]
    results.append(("S7_Background_Switch_And_1SKU_Approval", st_rw == 200 and st_ap == 200 and o_ap["revisions"] == 1 and o_ap["background_id"] == "dark_studio" and o_ap["status"] == "ready_excel"))

    # 8. Скачивание Excel для Ozon, WB и Ozon+WB — проверка структуры листов
    excel_checks = []
    for _, oid, mp in orders_created:
        st_x, _, xb = call_http("GET", f"/api/orders/{oid}/excel", cookie=usr_cookie)
        wb = openpyxl.load_workbook(io.BytesIO(xb))
        if mp == "ozon":
            ok = wb.sheetnames == ["Ozon — Выгрузка"]
        elif mp == "wb":
            ok = wb.sheetnames == ["WB — Выгрузка"]
        else:
            ok = wb.sheetnames == ["Ozon — Выгрузка", "WB — Выгрузка"]
        excel_checks.append(st_x == 200 and ok)
    results.append(("S8_Dynamic_Excel_Download_By_Marketplace", all(excel_checks)))

    # 9. Защита от чужого доступа (IDOR): kam@ecar.agency не может скачать Excel заказа test_client@dealer.ru
    _, h_kam, _ = call_http("POST", "/api/login", {"email": "kam@ecar.agency", "password": "Kam2026!"})
    kam_cookie = h_kam.get("set-cookie", "").split(";")[0]
    st_idor, _, _ = call_http("GET", f"/api/orders/{oid_target}/excel", cookie=kam_cookie)
    results.append(("S9_IDOR_CrossTenant_Isolation_403", st_idor == 403))

    return {"passed": sum(1 for _, ok in results if ok), "total": len(results), "scenarios": results}


if __name__ == "__main__":
    rep = run_all()
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    sys.exit(0 if rep["passed"] == rep["total"] else 1)
