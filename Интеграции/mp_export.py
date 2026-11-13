#!/usr/bin/env python3
"""Узел О2 (тип заказа «Обновление карточек», CPO 02.11.2026): выгрузка текущих карточек кабинета по API — ТОЛЬКО ЧТЕНИЕ.
  python3 mp_export.py "<папка заказа>"              по заявке: маркетплейсы, ID кабинетов, артикулы
  python3 mp_export.py --cab <ID> [--articles A,B] [--out <папка>]
Ключи — из репрайсера (cabinets.get_keys), в вывод и файлы не попадают.
Результат: «00 Текущие карточки/<мп>_<ID>.xlsx» (лист «Карточки» — строка на артикул, «Характеристики» — длинный формат)
и «<мп>_<ID>.snapshot.json» — снимок неизменяемых полей и контента «было» (для update_guard.py и пакета «было → стало»)."""
import json, os, sys, time, datetime, urllib.request, urllib.error
INT = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(INT); sys.path.insert(0, INT)
import cabinets

def post(url, body, headers, tries=4):
    for i in range(tries):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r: return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and i < tries - 1: time.sleep(2 + 3 * i); continue
            raise RuntimeError(f"{url.split('/', 3)[-1]}: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}")

# ---------- Ozon Seller API ----------
OZ = "https://api-seller.ozon.ru"
OZ_NAME, OZ_ANN, OZ_RICH = 4180, 4191, 11254   # «Название», «Аннотация», «Rich-контент JSON»

def ozon(keys):
    h = {"Client-Id": keys["client_id"], "Api-Key": keys["api_key"]}
    ids, last = [], ""
    while True:
        r = post(OZ + "/v3/product/list", {"filter": {"visibility": "ALL"}, "last_id": last, "limit": 1000}, h)["result"]
        ids += [x["product_id"] for x in r.get("items", [])]; last = r.get("last_id") or ""
        if not last or not r.get("items"): break
    info = {}
    for i in range(0, len(ids), 1000):
        for x in post(OZ + "/v3/product/info/list", {"product_id": ids[i:i + 1000]}, h).get("items", []): info[x["id"]] = x
    attrs = {}
    for i in range(0, len(ids), 1000):  # фильтр по product_id обязателен (без него API отвечает 404 item not found)
        r = post(OZ + "/v4/product/info/attributes", {"filter": {"product_id": ids[i:i + 1000], "visibility": "ALL"}, "limit": 1000, "last_id": ""}, h)
        for x in r.get("result", []): attrs[x["id"]] = x
    names = {}
    def attr_names(cat, typ):
        k = (cat, typ)
        if k not in names:
            try: names[k] = {a["id"]: a["name"] for a in post(OZ + "/v1/description-category/attribute", {"description_category_id": cat, "type_id": typ, "language": "DEFAULT"}, h).get("result", [])}
            except Exception: names[k] = {}
        return names[k]
    items = []
    for pid in ids:
        inf, at = info.get(pid, {}), attrs.get(pid, {})
        nm = attr_names(at.get("description_category_id") or inf.get("description_category_id"), at.get("type_id") or inf.get("type_id"))
        vals = {}
        for a in at.get("attributes", []):
            v = "; ".join(str(x.get("value", "")) for x in a.get("values", []))
            vals[a["id"]] = v
        imgs = at.get("images") or inf.get("images") or []
        imgs = [x if isinstance(x, str) else x.get("file_name") or x.get("url", "") for x in imgs]
        items.append({"article": inf.get("offer_id") or at.get("offer_id"), "mp_id": pid, "sku": inf.get("sku") or (inf.get("sources") or [{}])[0].get("sku"),
                      "name": inf.get("name") or at.get("name") or vals.get(OZ_NAME, ""), "description": vals.get(OZ_ANN, ""),
                      "rich": vals.get(OZ_RICH, ""), "images": imgs, "barcodes": inf.get("barcodes") or ([at["barcode"]] if at.get("barcode") else []),
                      "price": inf.get("price"), "old_price": inf.get("old_price"),
                      "attributes": {nm.get(k, f"attr_{k}"): v for k, v in vals.items() if k not in (OZ_ANN, OZ_RICH)},
                      "category": [at.get("description_category_id"), at.get("type_id")]})
    return items

# ---------- WB Content API ----------
WB = "https://content-api.wildberries.ru"

def wb(keys):
    h = {"Authorization": keys["api_key"]}; cur = {"limit": 100}; items = []
    while True:
        r = post(WB + "/content/v2/get/cards/list?locale=ru", {"settings": {"cursor": cur, "filter": {"withPhoto": -1}}}, h)
        for c in r.get("cards", []):
            items.append({"article": c.get("vendorCode"), "mp_id": c.get("nmID"), "imt_id": c.get("imtID"), "name": c.get("title", ""),
                          "description": c.get("description", ""), "rich": None, "images": [p.get("big") or p.get("c516x688") or "" for p in c.get("photos", [])],
                          "barcodes": [s for z in c.get("sizes", []) for s in z.get("skus", [])], "price": None, "old_price": None,
                          "attributes": {ch.get("name"): "; ".join(map(str, ch["value"])) if isinstance(ch.get("value"), list) else str(ch.get("value")) for ch in c.get("characteristics", [])},
                          "brand": c.get("brand"), "subject": c.get("subjectName")})
        cr = r.get("cursor", {}); n = len(r.get("cards", []))
        if n < 100: break
        cur = {"limit": 100, "updatedAt": cr.get("updatedAt"), "nmID": cr.get("nmID")}; time.sleep(0.7)
    return items

def filt(items, arts):
    if not arts: return items
    al = [a.lower() for a in arts]
    return [x for x in items if str(x["article"]).lower() in al or any(a in (x["name"] or "").lower() for a in al)]

def save(items, mp, cab, out):
    import openpyxl
    os.makedirs(out, exist_ok=True); base = os.path.join(out, f"{mp}_{cab}")
    snap = {"mp": mp, "cabinet": cab, "exported_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "count": len(items), "items": items}
    json.dump(snap, open(base + ".snapshot.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    wb_ = openpyxl.Workbook(); ws = wb_.active; ws.title = "Карточки"
    ws.append(["Артикул продавца", "ID на МП", "Название", "Длина названия", "Описание (начало)", "Длина описания", "Фото, шт", "Рич-контент", "Штрихкоды", "Цена", "Характеристик"])
    for x in items:
        ws.append([x["article"], x["mp_id"], x["name"], len(x["name"] or ""), (x["description"] or "")[:300], len(x["description"] or ""), len(x["images"]),
                   "н/д (нет в API WB)" if x["rich"] is None else ("есть" if x["rich"] else "нет"), ", ".join(map(str, x["barcodes"])), x["price"], len(x["attributes"])])
    w2 = wb_.create_sheet("Характеристики"); w2.append(["Артикул продавца", "Характеристика", "Значение"])
    for x in items:
        for k, v in x["attributes"].items(): w2.append([x["article"], k, v])
    w3 = wb_.create_sheet("Фото"); w3.append(["Артикул продавца", "№", "URL"])
    for x in items:
        for i, u in enumerate(x["images"], 1): w3.append([x["article"], i, u])
    wb_.save(base + ".xlsx")
    return {"mp": mp, "cabinet": cab, "cards": len(items), "xlsx": os.path.relpath(base + ".xlsx", ROOT)}

def run(cab, arts, out):
    k = cabinets.get_keys(cab)
    if k["mp"] == "ozon": items = ozon(k)
    elif k["mp"] == "wb": items = wb(k)
    else: raise RuntimeError(f"неизвестный маркетплейс у кабинета {cab}: {k['mp']}")
    return save(filt(items, arts), k["mp"], cab, out)

if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if "--cab" in a:
            arts = a[a.index("--articles") + 1].split(",") if "--articles" in a else []
            out = a[a.index("--out") + 1] if "--out" in a else os.path.join(INT, "state", "export")
            res = [run(a[a.index("--cab") + 1], arts, out)]
        else:
            folder = a[0] if os.path.isabs(a[0]) else os.path.join(ROOT, "00 Заказы", a[0])
            o = json.load(open(os.path.join(folder, "00 От дилера", "заявка_kaiten.json"), encoding="utf-8"))["order"]
            res = [run(o["cabinets"][mp], o.get("articles") or [], os.path.join(folder, "00 Текущие карточки")) for mp in o["marketplaces"] if mp in o.get("cabinets", {})]
        print(json.dumps(res, ensure_ascii=False))
    except Exception as ex:
        print(json.dumps({"error": str(ex)}, ensure_ascii=False)); sys.exit(2)
