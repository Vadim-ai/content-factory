#!/usr/bin/env python3
"""Публикация карточек в кабинет маркетплейса по API (CPO 13.11).

Запуск — только когда менеджер сам перенёс задачу Kaiten в «Отправить на маркетплейсы».

  python3 Интеграции/mp_publish.py "<папка заказа>"                    # dry-run: проверки + payload + отчёт, в кабинет НЕ пишет
  python3 Интеграции/mp_publish.py "<папка заказа>" --live             # запись в кабинет (после dry-run без ошибок)
  опции: --mp ozon|wb  --cabinet <ID>  --xlsx "<файл>"  --limit N (первые N строк — для пробной публикации)

Ozon:
  • товар уже есть в кабинете (offer_id найден) → обновляем характеристики, название, аннотацию, рич (/v1/product/attributes/update)
    и фото (/v1/product/pictures/import). Цену, остатки, габариты НЕ трогаем.
  • товара нет → создаём (/v3/product/import), только если цена есть в Excel дилера/заказа; цену конвейер не придумывает
    (пост 8 на холде) — без цены строка пропускается с пометкой.
  Категория и ID характеристик — из конфигурации шаблона Ozon в Excel (DESCRIPTION_CATEGORY_ID, XLS_TEMPLATE_INFO_BASE64).
WB: карточка есть (vendorCode) → обновляем название, описание, характеристики, фото (габариты — только пустые; цены и остатки не трогаем);
    нет → создаём карточку без цены (цены WB — отдельно). Права токена (категория «Контент», не read-only) проверяются заранее.

Перед записью обязательно: excel_check.py = 0 ошибок (и cards_check.py = 0, если есть Excel дилера), ключ кабинета из репрайсера.
Запись включается один раз CPO: файл Интеграции/state/publish_enabled (до этого --live работает как dry-run).\nКлючи не печатаются. Итог: «06 Excel/_публикация/<мп> <время>.md|.json», журнал — Интеграции/state/publish_log.jsonl.
"""
import argparse, base64, datetime as dt, json, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cabinets  # noqa: E402
from excel_check import Sheet, num  # noqa: E402

OZ = "https://api-seller.ozon.ru"
OZ_NAME = 4180
LOG = HERE / "state" / "publish_log.jsonl"


def post(url, body, h, tries=4):
    for i in range(tries):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **h})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and i < tries - 1:
                time.sleep(2 + 3 * i)
                continue
            raise RuntimeError(f"{url.split('/', 3)[-1]}: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:300]}")


def template_info(sh):
    cfg = {}
    for r in sh.wb["configs"].iter_rows(values_only=True):
        if r and r[0]:
            cfg[r[0]] = [x for x in r[1:] if x not in (None, "")]
    info = json.loads(base64.b64decode("".join(cfg["XLS_TEMPLATE_INFO_BASE64"]) + "==="))
    cat = int(cfg["DESCRIPTION_CATEGORY_ID"][0])
    attrs = {a["Name"]: a for a in info["attributes"].values()}
    typ = next(iter((attrs.get("Тип", {}).get("LookupData") or {}).get("Values", {}).values()), {}).get("ID")
    return cat, typ, attrs, info.get("additional_column_by_name", {})


def ozon_rows(sh, limit=None):
    cat, typ, attrs, base = template_info(sh)
    base_cols = set(base.values())
    items, errs = [], []
    for i in sh.rows[: limit or None]:
        g = lambda name: sh.get(i, sh.find(name))
        oid = str(g("Артикул")).strip()
        a_list, bad = [], []
        for h, j in sh.col.items():
            name = h.rstrip("*").strip()
            if name in base_cols or name not in attrs:
                continue
            v = sh.get(i, j)
            if v in (None, ""):
                continue
            a = attrs[name]
            if a.get("ComplexID"):
                continue  # видео / PDF — не публикуем
            lookup = (a.get("LookupData") or {}).get("Values") or {}
            parts = [p.strip() for p in str(v).split(";") if p.strip()] if a.get("IsCollection") else [str(v).strip()]
            vals = []
            for p in parts:
                if lookup:
                    hit = next((x for x in lookup.values() if str(x["Value"]).strip().lower() == p.lower()), None)
                    if not hit and num(p):
                        hit = next((x for x in lookup.values() if str(x["Value"]).strip() == str(int(num(p)[0]))), None)
                    if hit:
                        vals.append({"dictionary_value_id": int(hit["ID"]), "value": str(hit["Value"])})
                    else:
                        bad.append(f"{name}: «{p}» нет в справочнике")
                else:
                    if a["Type"] in ("Decimal", "Integer") and num(p):
                        p = str(int(num(p)[0])) if a["Type"] == "Integer" or float(num(p)[0]).is_integer() else str(num(p)[0])
                    vals.append({"value": p})
            if vals:
                a_list.append({"complex_id": 0, "id": int(a["ID"]), "values": vals})
        title = g("Название товара")
        if title:
            a_list.append({"complex_id": 0, "id": OZ_NAME, "values": [{"value": str(title)}]})
        pics = [str(g("Ссылка на главное фото") or "").strip()] + [u.strip() for u in re.split(r"[\s;]+", str(g("Ссылки на дополнительные фото") or "")) if u.strip()]
        pics = [u for u in pics if u.startswith("http")]
        price = num(g("Предельная цена, руб."))
        items.append({"offer_id": oid, "name": str(title or ""), "attributes": a_list, "images": pics[:30],
                      "price": str(int(price[0])) if price else None,
                      "vat": str(round(float(num(g('НДС, %'))[0]) / 100, 2)) if num(g("НДС, %")) else "0.22",
                      "weight": int(num(g("Вес в упаковке, г"))[0]) if num(g("Вес в упаковке, г")) else None,
                      "depth": int(num(g("Длина упаковки, мм"))[0]) if num(g("Длина упаковки, мм")) else None,
                      "width": int(num(g("Ширина упаковки, мм"))[0]) if num(g("Ширина упаковки, мм")) else None,
                      "height": int(num(g("Высота упаковки, мм"))[0]) if num(g("Высота упаковки, мм")) else None})
        if bad:
            errs.append(f"{oid}: " + "; ".join(bad[:4]))
    return cat, typ, items, errs


def existing(h, offer_ids):
    found = {}
    for k in range(0, len(offer_ids), 1000):
        r = post(OZ + "/v3/product/info/list", {"offer_id": offer_ids[k:k + 1000]}, h)
        for x in r.get("items", []):
            found[x["offer_id"]] = x["id"]
    return found


def wait_task(h, task_id, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = post(OZ + "/v1/product/import/info", {"task_id": task_id}, h).get("result", {})
        items = r.get("items", [])
        if items and all(x.get("status") not in ("pending", "processing", "") for x in items):
            return items
        time.sleep(5)
    return [{"offer_id": "?", "status": "timeout", "errors": [{"message": f"task {task_id} не завершилась за {timeout} с"}]}]


def find_xlsx(od, mp):
    xs = sorted((od / "06 Excel").glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    pref = [p for p in xs if p.name.lower().startswith(mp) or ("озон" in p.name.lower() and mp == "ozon") or ("вб" in p.name.lower() and mp == "wb")]
    filled = [p for p in pref if "_заполнено" in p.name]
    return (filled or pref or [None])[0]


def run_check(cmd):
    r = subprocess.run([sys.executable, *cmd], capture_output=True, text=True)
    return r.returncode, (r.stdout or r.stderr)[-1500:]


# ---------- WB Content API (CPO 13.11) ----------
WB = "https://content-api.wildberries.ru"
WB_SKIP = {"Группа", "Артикул продавца", "Артикул WB", "Наименование", "Категория продавца", "Бренд", "Описание", "Фото", "Видео",
           "Дополнительный GTIN", "Количество мест (шт.)", "Вес (кг)", "Вес с упаковкой (кг)", "Высота упаковки", "Длина упаковки",
           "Ширина упаковки", "Цена", "Скидка", "Артикул OZON"}


def wb_scope_problem(token):
    try:
        p = token.split(".")[1]
        d = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:
        return "не похож на токен WB API"
    s = int(d.get("s", 0))
    if not s >> 1 & 1:
        return "нет доступа к категории «Контент»"
    if s >> 30 & 1:
        return "токен только для чтения"
    if d.get("exp") and d["exp"] < time.time():
        return "срок токена истёк"
    return None


def wb_get(url, h):
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def wb_cards(h):
    cur, out = {"limit": 100}, []
    while True:
        r = post(WB + "/content/v2/get/cards/list?locale=ru", {"settings": {"cursor": cur, "filter": {"withPhoto": -1}}}, h)
        out += r.get("cards", [])
        if len(r.get("cards", [])) < 100:
            return out
        c = r.get("cursor", {})
        cur = {"limit": 100, "updatedAt": c.get("updatedAt"), "nmID": c.get("nmID")}
        time.sleep(0.7)


def wb_publish(sh, h, a, od, outdir, ts, rep, cab):
    cards = wb_cards(h)
    by_vc = {c.get("vendorCode"): c for c in cards}
    subj = max({c.get("subjectID") for c in cards if "автомоб" in str(c.get("subjectName", "")).lower()} or {None},
               key=lambda s: sum(1 for c in cards if c.get("subjectID") == s))
    if not subj:
        try:
            r = wb_get(WB + "/content/v2/object/all?name=" + urllib.parse.quote("Автомобили") + "&limit=50", h)
            subj = next((x["subjectID"] for x in r.get("data", []) if "нов" in x.get("subjectName", "").lower()), None)
        except Exception as e:
            rep.append(f"- справочник предметов WB недоступен: {str(e)[:120]}")
    if not subj:
        rep += ["", "## Остановлено", "- не найден предмет WB «Автомобили новые»"]
        (outdir / f"wb {ts}.md").write_text("\n".join(rep), encoding="utf-8")
        print("\n".join(rep))
        return 1
    charcs = {c["name"].strip().lower(): c for c in wb_get(WB + f"/content/v2/object/charcs/{subj}?locale=ru", h).get("data", [])}
    g = lambda i, n: sh.get(i, sh.find(n))
    upd, new, media, miss = [], [], [], set()
    for i in sh.rows[: a.limit or None]:
        vc = str(g(i, "Артикул продавца")).strip()
        ch = []
        for hname, j in sh.col.items():
            if hname in WB_SKIP:
                continue
            v = sh.get(i, j)
            if v in (None, ""):
                continue
            c = charcs.get(re.sub(r"\s*\(.*?\)\s*$", "", hname).strip().lower()) or charcs.get(hname.strip().lower())
            if not c:
                miss.add(hname)
                continue
            if c.get("charcType") == 4:
                n = num(v)
                if not n:
                    continue
                ch.append({"id": c["charcID"], "value": n[0]})
            else:
                ch.append({"id": c["charcID"], "value": [p.strip() for p in str(v).split(";") if p.strip()]})
        dims = {"length": int(num(g(i, "Длина упаковки"))[0]) if num(g(i, "Длина упаковки")) else None,
                "width": int(num(g(i, "Ширина упаковки"))[0]) if num(g(i, "Ширина упаковки")) else None,
                "height": int(num(g(i, "Высота упаковки"))[0]) if num(g(i, "Высота упаковки")) else None,
                "weightBrutto": num(g(i, "Вес с упаковкой (кг)"))[0] if num(g(i, "Вес с упаковкой (кг)")) else None}
        photos = [u.strip() for u in re.split(r"[;\s]+", str(g(i, "Фото") or "")) if u.strip().startswith("http")]
        if vc in by_vc:
            old = by_vc[vc]
            merged = {x["id"]: x for x in old.get("characteristics", []) if "id" in x}
            merged.update({x["id"]: x for x in ch})
            card = {"nmID": old["nmID"], "vendorCode": vc, "brand": old.get("brand") or g(i, "Бренд"),
                    "title": g(i, "Наименование") or old.get("title"), "description": g(i, "Описание") or old.get("description"),
                    "dimensions": {k: v for k, v in {**{x: y for x, y in (old.get("dimensions") or {}).items() if x in ("length", "width", "height", "weightBrutto")},
                                                     **{k: v for k, v in dims.items() if v and not (old.get("dimensions") or {}).get(k)}}.items() if v},
                    "characteristics": [{"id": k, "value": v["value"]} for k, v in merged.items()],
                    "sizes": [{k: z[k] for k in ("chrtID", "techSize", "wbSize", "skus") if k in z} for z in old.get("sizes", [])]}
            upd.append(card)
            if photos:
                media.append({"nmId": old["nmID"], "data": photos[:30]})
        else:
            new.append({"subjectID": subj, "variants": [{"vendorCode": vc, "title": g(i, "Наименование"), "description": g(i, "Описание"),
                                                         "brand": g(i, "Бренд"), "dimensions": {k: v for k, v in dims.items() if v},
                                                         "characteristics": ch}], "_photos": photos})
    if cards and new and not upd:
        rep += ["", "## Остановлено", f"- ни один артикул Excel не найден среди {len(cards)} карточек кабинета — публикация создала бы дубли. "
                "Артикулы должны быть как в кабинете дилера (выгрузка mp_export.py / Excel дилера)."]
        (outdir / f"wb {ts}.md").write_text("\n".join(rep), encoding="utf-8")
        print("\n".join(rep))
        return 1
    rep += [f"- Excel: {sh.path.name}, строк {len(sh.rows[: a.limit or None])}; предмет WB {subj}",
            f"- уже в кабинете (обновим описание, характеристики, фото): {len(upd)}",
            f"- новых (создадим карточку без цены, фото после создания): {len(new)}"]
    if miss:
        rep.append(f"- колонки без характеристики WB (пропущены): {', '.join(sorted(miss))[:300]}")
    payload = {"subject": subj, "update": upd, "media": media, "upload": [{k: v for k, v in n.items() if k != "_photos"} for n in new]}
    (outdir / f"wb {ts} payload.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    results = []
    if a.live:
        for k in range(0, len(upd), 100):
            try:
                r = post(WB + "/content/v2/cards/update", upd[k:k + 100], h)
                results.append({"op": "update", "n": len(upd[k:k + 100]), "status": "error" if r.get("error") else "sent", "msg": r.get("errorText", "")})
            except Exception as e:
                results.append({"op": "update", "status": "error", "msg": str(e)[:300]})
        for k in range(0, len(payload["upload"]), 100):
            try:
                r = post(WB + "/content/v2/cards/upload", payload["upload"][k:k + 100], h)
                results.append({"op": "upload", "n": len(payload["upload"][k:k + 100]), "status": "error" if r.get("error") else "sent", "msg": r.get("errorText", "")})
            except Exception as e:
                results.append({"op": "upload", "status": "error", "msg": str(e)[:300]})
        for m in media:
            try:
                r = post(WB + "/content/v3/media/save", m, h)
                results.append({"op": "media", "nmId": m["nmId"], "status": "error" if r.get("error") else "sent", "msg": r.get("errorText", "")})
            except Exception as e:
                results.append({"op": "media", "nmId": m["nmId"], "status": "error", "msg": str(e)[:200]})
        time.sleep(15)
        try:
            errs = wb_get(WB + "/content/v2/cards/error/list?locale=ru", h).get("data") or []
            mine = {v["vendorCode"] for v in upd} | {n["variants"][0]["vendorCode"] for n in new}
            for e in errs:
                vcs = e.get("vendorCodes") or [e.get("vendorCode")]
                if set(vcs) & mine:
                    results.append({"op": "async", "status": "error", "msg": f"{', '.join(vcs)[:80]}: {'; '.join(e.get('errors') or [])[:200]}"})
        except Exception as e:
            results.append({"op": "async", "status": "unknown", "msg": f"список ошибок WB недоступен: {str(e)[:120]}"})
        if new:
            rep.append(f"- фото новых карточек ({len(new)}) — следующим запуском, когда WB присвоит nmID")
        fails = [r for r in results if r.get("status") == "error"]
        rep += ["", "## Итог записи", f"- операций: {len(results)}, с ошибками: {len(fails)}", *[f"- {r['op']}: {r.get('msg')}" for r in fails[:40]]]
        (outdir / f"wb {ts} result.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "order": od.name, "mp": "wb", "cabinet": cab, "updated": len(upd), "created": len(new), "fails": len(fails)}, ensure_ascii=False) + "\n")
    else:
        rep += ["", "В кабинет ничего не записано (dry-run). Запись: тот же вызов с --live."]
    text = "\n".join(rep)
    (outdir / f"wb {ts}.md").write_text(text, encoding="utf-8")
    print(text)
    return 1 if a.live and [r for r in results if r.get("status") == "error"] else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order")
    ap.add_argument("--mp", default="ozon", choices=["ozon", "wb"])
    ap.add_argument("--cabinet")
    ap.add_argument("--xlsx")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    od = Path(a.order)
    ts = dt.datetime.now().strftime("%Y-%m-%d %H-%M")
    outdir = od / "06 Excel" / "_публикация"
    outdir.mkdir(parents=True, exist_ok=True)
    rep = [f"# Публикация {a.mp.upper()} — {od.name} — {'ЗАПИСЬ' if a.live else 'проверка (dry-run)'} {ts}", ""]
    order = {}
    z = od / "00 От дилера" / "заявка_kaiten.json"
    if z.exists():
        order = json.loads(z.read_text(encoding="utf-8")).get("order", {})
    cab = a.cabinet or (order.get("cabinets") or {}).get(a.mp)
    x = Path(a.xlsx) if a.xlsx else find_xlsx(od, a.mp)
    blockers = []
    if a.live and not (HERE / "state" / "publish_enabled").exists():
        rep.append("- ВНИМАНИЕ: запись в кабинеты ещё не включена CPO (нет Интеграции/state/publish_enabled) — выполнен dry-run")
        a.live = False
    if not cab:
        blockers.append(f"нет ID кабинета {a.mp.upper()} в задаче (поле кабинетов) — спросить инициатора")
    if not x or not x.exists():
        blockers.append(f"нет Excel {a.mp.upper()} в «06 Excel»")
    if x and x.exists():
        code, out = run_check([str(HERE / "excel_check.py"), str(x), "--quiet"])
        rep.append(f"- excel_check: {out.strip().splitlines()[-1] if out.strip() else code}")
        if code != 0:
            blockers.append("excel_check не прошёл — сначала исправить Excel (excel_check.py --fix)")
        if any((od / "00 От дилера").glob("*.xls*")) and (od / "02 Слайды").is_dir():
            code2, out2 = run_check([str(HERE / "cards_check.py"), str(od)])
            rep.append(f"- cards_check: код {code2}")
            if code2 == 1:
                blockers.append("cards_check: карточки не совпадают с Excel дилера")
    keys, h = None, None
    if cab and not blockers:
        try:
            keys = cabinets.get_keys(cab)
            if a.mp == "wb":
                h = {"Authorization": keys["api_key"]}
                bad = wb_scope_problem(keys["api_key"])
                if bad:
                    blockers.append(f"токен WB кабинета {cab}: {bad}")
            else:
                h = {"Client-Id": keys["client_id"], "Api-Key": keys["api_key"]}
            rep.append(f"- кабинет {cab}: {keys.get('dealer') or ''} {keys.get('city') or ''}".rstrip())
        except Exception as e:
            blockers.append(f"ключ кабинета {cab}: {e}")
    if blockers:
        rep += ["", "## Остановлено", *[f"- {b}" for b in blockers]]
        text = "\n".join(rep)
        (outdir / f"{a.mp} {ts}.md").write_text(text, encoding="utf-8")
        print(text)
        sys.exit(1)
    if a.mp == "wb":
        sys.exit(wb_publish(Sheet(x), h, a, od, outdir, ts, rep, cab))

    sh = Sheet(x)
    cat, typ, items, map_errs = ozon_rows(sh, a.limit)
    have = existing(h, [i["offer_id"] for i in items])
    upd = [i for i in items if i["offer_id"] in have]
    new = [i for i in items if i["offer_id"] not in have]
    if new and not upd:
        try:
            total = post(OZ + "/v3/product/list", {"filter": {"visibility": "ALL"}, "last_id": "", "limit": 1}, h)["result"].get("total", 0)
        except Exception:
            total = 0
        if total:
            rep += ["", "## Остановлено", f"- ни один артикул Excel не найден среди {total} товаров кабинета — публикация создала бы дубли. "
                    "Артикулы должны быть как в кабинете дилера (выгрузка mp_export.py / Excel дилера)."]
            (outdir / f"ozon {ts}.md").write_text("\n".join(rep), encoding="utf-8")
            print("\n".join(rep))
            sys.exit(1)
    new_ok = [i for i in new if i["price"]]
    skipped = [i["offer_id"] for i in new if not i["price"]]
    rep += [f"- Excel: {x.name}, строк {len(items)}; категория {cat}, тип {typ}",
            f"- уже в кабинете (обновим характеристики и фото): {len(upd)}",
            f"- новых с ценой из Excel (создадим): {len(new_ok)}",
            f"- новых без цены (пропуск — цену конвейер не ставит): {len(skipped)}"]
    if map_errs:
        rep += ["", "## Значения не из справочника Ozon (будут пропущены)", *[f"- {e}" for e in map_errs[:30]]]
    payload = {"category": cat, "type": typ,
               "update": [{"offer_id": i["offer_id"], "attributes": i["attributes"]} for i in upd],
               "pictures": [{"product_id": have[i["offer_id"]], "images": i["images"]} for i in upd if i["images"]],
               "import": [{"offer_id": i["offer_id"], "name": i["name"], "description_category_id": cat, "type_id": typ,
                           "price": i["price"], "vat": i["vat"], "currency_code": "RUB",
                           "weight": i["weight"], "weight_unit": "g", "depth": i["depth"], "width": i["width"],
                           "height": i["height"], "dimension_unit": "mm", "images": i["images"][1:],
                           "primary_image": i["images"][0] if i["images"] else "", "attributes": i["attributes"]} for i in new_ok],
               "skipped_no_price": skipped}
    (outdir / f"ozon {ts} payload.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    results = []
    if a.live:
        for k in range(0, len(payload["update"]), 100):
            tid = post(OZ + "/v1/product/attributes/update", {"items": payload["update"][k:k + 100]}, h).get("task_id")
            results += [{"op": "attributes", **r} for r in wait_task(h, tid)]
        for p in payload["pictures"]:
            try:
                post(OZ + "/v1/product/pictures/import", p, h)
                results.append({"op": "pictures", "product_id": p["product_id"], "status": "sent"})
            except Exception as e:
                results.append({"op": "pictures", "product_id": p["product_id"], "status": "failed", "errors": [{"message": str(e)[:200]}]})
        for k in range(0, len(payload["import"]), 100):
            tid = post(OZ + "/v3/product/import", {"items": payload["import"][k:k + 100]}, h).get("result", {}).get("task_id")
            results += [{"op": "import", **r} for r in wait_task(h, tid)]
        fails = [r for r in results if r.get("status") not in ("imported", "sent", "processed", "success")]
        rep += ["", "## Итог записи", f"- операций: {len(results)}, с ошибками: {len(fails)}"]
        rep += [f"- {r.get('offer_id') or r.get('product_id')}: {r.get('status')} — " +
                "; ".join(e.get("message", "")[:120] for e in r.get("errors", []))[:300] for r in fails[:40]]
        (outdir / f"ozon {ts} result.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "order": od.name, "mp": "ozon", "cabinet": cab, "updated": len(upd),
                                "created": len(new_ok), "skipped": len(skipped), "fails": len(fails)}, ensure_ascii=False) + "\n")
    else:
        rep += ["", "В кабинет ничего не записано (dry-run). Запись: тот же вызов с --live."]
    text = "\n".join(rep)
    (outdir / f"ozon {ts}.md").write_text(text, encoding="utf-8")
    print(text)
    sys.exit(0 if not a.live or not [r for r in results if r.get("status") not in ("imported", "sent", "processed", "success")] else 1)


if __name__ == "__main__":
    main()
