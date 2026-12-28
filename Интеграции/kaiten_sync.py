#!/usr/bin/env python3
"""Kaiten -> конвейер E.Car. Только чтение (запись в Kaiten выключена, пока CPO не разрешит).
Запуск из корня папки «Конвейер агентов»:  python3 "Интеграции/kaiten_sync.py" [--card ID]
Печатает JSON со списком новых задач и создаёт папки заказов с файлами дилера и SKU."""
try:
    import truststore; truststore.inject_into_ssl()  # доверять сертификатам macOS (прокси/VPN с самоподписанным корнем)
except Exception:
    pass
import os, re, sys, json, datetime, urllib.request, urllib.error, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD_ID, COL_WORK, COL_DONE = 1964176, 6784789, 6784793  # доска «Конвейер контента» (с 23.10.2026; старая 1492459)
COL_PRICE_APPROVAL = 6990633  # «Согласование цен» (v2, 28.12): согласование цен из таблицы/фида/репрайсера с KAM
COL_REVIEW, COL_REWORK, COL_APPROVED = 6784790, 6784791, 6784792  # На согласовании, Доработка, Согласовано
COL_PUBLISH = 6847088  # «Отправить на маркетплейсы» (CPO 13.11): менеджер переносит сюда после проверки Excel → публикация по API
PROP_FEED_OR_SITE = "id_700518"  # поле карточки «Фид / сайт дилера» (v2, 28.12)
COLS = {"work": COL_WORK, "price_approval": COL_PRICE_APPROVAL, "review": COL_REVIEW, "rework": COL_REWORK, "approved": COL_APPROVED, "done": COL_DONE, "publish": COL_PUBLISH}
BOT = "Конвейер E.Car:"  # префикс наших комментариев
BRANDS = {"ЧАНГАН": "CHANGAN", "ЧЕРИ": "CHERY", "ТЕНЕТ": "TENET", "ОМОДА": "OMODA", "ДЖЕКУ": "JAECOO",
          "ХАВАЛ": "HAVAL", "ДЖИЛИ": "GEELY", "БАИК": "BAIC", "ЭКСИД": "EXEED", "ДЖЕТУР": "JETOUR"}
MPS = {"ВБ": "wb", "WB": "wb", "ОЗОН": "ozon", "OZON": "ozon"}

def env():
    e = {}
    for line in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.strip().split("=", 1); e[k] = v
    return e

E = env(); BASE = f"https://{E['KAITEN_DOMAIN']}/api/latest"
def api(path, raw=False):
    req = urllib.request.Request(path if path.startswith("http") else BASE + path,
                                 headers={"Authorization": f"Bearer {E['KAITEN_TOKEN']}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if raw else json.loads(data)

TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a","b","v","g","d","e","e","zh","z","i","y","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","sch","","y","","e","yu","ya"]))
def translit(s):
    out = "".join((TR[c.lower()].upper() if c.isupper() else TR[c]) if c.lower() in TR else c for c in s)
    return re.sub(r"[^A-Za-z0-9_.\-]", "", out)

def parse_title(t):
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s+", t)]
    dealer = parts[0] if parts else ""
    brand_ru = parts[1].upper() if len(parts) > 1 else ""
    brand = BRANDS.get(brand_ru, brand_ru)
    mps = [MPS[p.upper()] for p in parts[2:3] if p.upper() in MPS]
    return dealer, brand, mps, " - ".join(parts[3:]) if len(parts) > 3 else ""

def parse_desc(d):
    cab = {}
    for key, mp in (("ВБ|WB", "wb"), ("ОЗОН|OZON|Озон", "ozon")):
        m = re.search(rf"(?:{key})\s*[-–:]\s*(\d{{5,}})", d or "", re.I)
        if m: cab[mp] = m.group(1)
    mps = [mp for k, mp in (("ВБ", "wb"), ("ОЗОН", "ozon")) if re.search(rf"только\s+(?:с\s+)?{k}\b", (d or ""), re.I)]
    return cab, mps

def read_stock(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    if "Остатки" not in wb.sheetnames: return read_stock_free(wb)
    ws = wb["Остатки"]; rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h or "").strip() for h in rows[0]]
    req = [h for h in hdr if h.endswith("*")]
    skus, issues = [], []
    for i, r in enumerate(rows[1:], start=2):
        if sum(v not in (None, "") for v in r) <= 1: continue  # пустая строка или только предзаполненный бренд
        rec = {h.rstrip("*").strip(): (v.strip() if isinstance(v, str) else v) for h, v in zip(hdr, r)}
        miss = [h.rstrip("*").strip() for h, v in zip(hdr, r) if h in req and v in (None, "")]
        if miss: issues.append({"row": i, "model": f"{rec.get('Модель')} {rec.get('Комплектация (англ)')} {rec.get('Цвет кузова')}", "missing": miss})
        skus.append(rec)
    return {"skus": skus, "issues": issues}

SYN = {"Бренд": ("бренд", "марка"), "Модель": ("модель",), "Год": ("год", "год производства", "год выпуска"),
       "Комплектация (рус)": ("комплектация", "комплектация (рус)"), "Модификация": ("пакет", "модификация", "двигатель", "исполнение"),
       "Привод": ("привод",), "Цвет кузова": ("цвет кузова", "цвет экстерьера", "цвет"), "Цвет салона": ("цвет салона", "цвет интерьера"),
       "Цена для маркетплейсов, ₽": ("цена для озон", "цена для вб", "цена для мп", "цена для маркетплейсов", "цена"), "VIN": ("vin",)}

def read_stock_free(wb):
    """Остатки в свободном формате дилера: любой лист с колонками «Модель», «Комплектация», цвет. Строка = авто (VIN) или позиция с количеством."""
    for ws in wb.worksheets:
        rows = [r for r in ws.iter_rows(values_only=True)]
        if not rows: continue
        hdr = [str(h or "").strip().lower() for h in rows[0]]
        col = {}
        for key, names in SYN.items():
            for n in names:
                if n in hdr and key not in col: col[key] = hdr.index(n)
        qty = next((hdr.index(n) for n in ("кол-во", "количество", "остаток") if n in hdr), None)
        if "Модель" not in col or "Комплектация (рус)" not in col: continue
        groups, issues = {}, []
        for i, r in enumerate(rows[1:], start=2):
            if sum(v not in (None, "") for v in r) <= 1: continue
            rec = {k: (r[j].strip() if isinstance(r[j], str) else r[j]) for k, j in col.items() if j < len(r)}
            miss = [k for k in ("Модель", "Комплектация (рус)", "Цвет кузова") if rec.get(k) in (None, "")]
            if miss: issues.append({"row": i, "model": f"{rec.get('Модель')} {rec.get('Комплектация (рус)')}", "missing": miss})
            key = tuple(rec.get(k) for k in ("Модель", "Комплектация (рус)", "Модификация", "Год", "Привод", "Цвет кузова", "Цвет салона"))
            g = groups.setdefault(key, {**{k: v for k, v in rec.items() if k != "VIN"}, **{f"ТТХ: {a}": b for a, b in parse_mod(rec.get("Модификация")).items()}, "Кол-во": 0, "VIN": []})
            g["Кол-во"] += int(r[qty] or 1) if qty is not None else 1
            if rec.get("VIN"): g["VIN"].append(rec["VIN"])
        return {"skus": list(groups.values()), "issues": issues, "format": f"свободный (лист «{ws.title}»)"}
    return None

def parse_mod(s):
    """«1.5 DCT 4WD (150 л.с.)» → точные поля позиции: объём, турбо, КПП, привод, мощность."""
    s = str(s or ""); u = s.upper(); out = {}
    m = re.search(r"(\d[.,]\d)\s*(T|Т|TGDI|TD)?\b", u)
    if m: out["Объём, л"] = m.group(1).replace(",", "."); out["Турбо"] = bool(m.group(2)) or None
    m = re.search(r"(\d{2,3})\s*Л\.?\s*С", u)
    if m: out["Мощность, л.с."] = int(m.group(1))
    if re.search(r"4WD|AWD|4X4|ПОЛН", u): out["Привод"] = "полный"
    elif re.search(r"RWD|ЗАДН", u): out["Привод"] = "задний"
    elif re.search(r"2WD|FWD|ПЕРЕДН", u): out["Привод"] = "передний"
    if re.search(r"\d?\s*DCT|DHT|РОБОТ", u):
        md = re.search(r"(?<![\d.])(\d)\s*DCT", u); out["КПП"] = "робот " + (md.group(1) + "DCT" if md else "DCT")
    elif re.search(r"\d?\s*MT\b|МЕХАН|МКПП", u): out["КПП"] = "механика"
    elif re.search(r"CVT|ВАРИАТ", u): out["КПП"] = "вариатор"
    elif re.search(r"\d?\s*AT\b|АВТОМАТ|АКПП", u): out["КПП"] = "автомат"
    return out

def position_key(rec):
    """Ключ позиции: БРЕНД | МОДЕЛЬ | КОМПЛЕКТАЦИЯ | ГОД | МОДИФИКАЦИЯ (объём КПП привод л.с.) — уровень, на котором делается карточка."""
    pm = parse_mod(rec.get("Модификация") or " ".join(str(rec.get(k) or "") for k in ("Объём двигателя", "Объём", "Привод")))
    mod = " ".join(str(x) for x in (pm.get("Объём, л"), pm.get("КПП"), pm.get("Привод"), f"{pm['Мощность, л.с.']} л.с." if pm.get("Мощность, л.с.") else None) if x)
    return " | ".join(str(rec.get(k) or "").upper().strip() for k in ("Бренд", "Модель", "Комплектация (рус)", "Год")) + (f" | {mod.upper()}" if mod else "")


UPDATE_TAG = "обновление карточек"  # тип заказа 2 (CPO 02.11.2026): тег Kaiten «Обновление карточек»
SCOPE = {"photos": r"фото|слайд|картинк|изображ", "names": r"назван|заголов", "description": r"описан|аннотац",
         "rich": r"рич|rich", "attributes": r"характерист|атрибут|ттх"}

def order_type(card):
    tags = [str((t or {}).get("name", "") if isinstance(t, dict) else t).strip().lower() for t in (card.get("tags") or [])]
    return "update" if any(UPDATE_TAG in t for t in tags) else "new"

def parse_update(d):
    """«Обновить: фото, описание» → ["photos","description"]; «Артикулы: A1, A2» → ["A1","A2"]. Пусто — None."""
    d = d or ""; scope = None; arts = None
    m = re.search(r"обновить\s*[:\-–]\s*([^\n]+)", d, re.I)
    if m: scope = [k for k, rx in SCOPE.items() if re.search(rx, m.group(1), re.I)] or None
    m = re.search(r"артикул\w*\s*[:\-–]\s*([^\n]+)", d, re.I)
    if m: arts = [a.strip() for a in re.split(r"[,;]\s*", m.group(1)) if a.strip()] or None
    return scope, arts

def known_folder(card_id):
    """Папка заказа, уже принятого из этой карточки (по заявка_kaiten.json), или None."""
    import glob
    for f in glob.glob(os.path.join(ROOT, "00 Заказы", "*", "00 От дилера", "заявка_kaiten.json")) + glob.glob(os.path.join(ROOT, "00 Заказы", "*", "*", "00 От дилера", "заявка_kaiten.json")):  # 10.11: «/» в имени бренда даёт вложенную папку
        try:
            if json.load(open(f, encoding="utf-8"))["order"].get("kaiten_id") == card_id: return f
        except Exception: pass
    return None

def intake(card):
    kf = known_folder(card["id"])
    if kf:  # уже принята — папку не создаём, заявку не перезаписываем; докачиваем вложения, добавленные позже
        o = json.load(open(kf, encoding="utf-8"))["order"]; o["known"] = True
        dd = os.path.dirname(kf); got = []
        for f in card.get("files") or []:
            name = f["name"].replace("\u00a0", " ")
            dst = os.path.join(dd, name)
            if not os.path.exists(dst) and not os.path.exists(os.path.join(dd, f["name"])):
                try: open(dst, "wb").write(api(f["url"], raw=True)); got.append(name)
                except Exception: pass
        if got: o["new_files"] = got
        return o
    dealer, brand, mps_t, task = parse_title(card["title"])
    cab, only = parse_desc(card.get("description") or "")
    mps = only or mps_t or list(cab.keys())
    otype = order_type(card)
    date = datetime.date.today().strftime("%d.%m.%Y")
    fname = re.sub(r"[^A-Za-zА-Яа-яЁё0-9\-]", "", dealer.replace(" ", "-")) + f"_{brand}_{'обновление_' if otype == 'update' else ''}{date}"
    oid = translit(fname)  # id записи на пульте — только латиница
    folder = os.path.join(ROOT, "00 Заказы", fname)
    for sub in ("00 От дилера", "00 Фото от дилера", "01 Паспорт модели", "02 Слайды", "03 Контроль", "04 AB-тест", "05 Тексты", "06 Excel", "07 Цены") + (("00 Текущие карточки",) if otype == "update" else ()):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
    stock, files = None, []
    for f in card.get("files") or []:
        dst = os.path.join(folder, "00 От дилера", f["name"].replace("\u00a0", " "))
        if not os.path.exists(dst):
            open(dst, "wb").write(api(f["url"], raw=True))
        files.append(f["name"])
        if f["name"].lower().endswith(".xlsx") and stock is None:
            stock = read_stock(dst)
    missing = []
    if not dealer: missing.append("название дилера в заголовке")
    if not brand: missing.append("бренд в заголовке")
    if not mps: missing.append("маркетплейс (ВБ / Озон)")
    scope, arts = parse_update(card.get("description") or "")
    if otype == "update":  # тип 2: остатки не нужны; ID кабинета и «Обновить: …» обязательны
        missing += [f"ID кабинета {'ВБ' if mp == 'wb' else 'Озон'} в описании (строка «{'ВБ' if mp == 'wb' else 'Озон'} - 1234567»)" for mp in mps if mp not in cab]
        if not scope: missing.append("что обновить (строка «Обновить: фото, названия, описание, рич-контент, характеристики»)")
        order_upd = {"type": "update", "update_scope": scope or [], "articles": arts or []}
        models = []
        order = {"id": oid, "folder": fname, "source": "kaiten", "kaiten_id": card["id"], "kaiten_url": f"https://{E['KAITEN_DOMAIN']}/space/657224/boards/card/{card['id']}",
                 "dealer": dealer, "brand": brand, "marketplaces": mps, "cabinets": cab, "task": task, "description": card.get("description"),
                 "files": files, "models": models, "sku_count": 0, "units": 0, "pricing": {"source": "не меняется"}, "missing": missing, **order_upd}
        json.dump({"order": order, "skus": []}, open(os.path.join(folder, "00 От дилера", "заявка_kaiten.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        return order
    # ID кабинета — необязателен (решение CPO 23.10.2026): цены не ставим, загрузка ручная
    if stock is None: missing.append("файл остатков (шаблон «локальный склад»)")
    else:
        for it in stock["issues"]: missing.append(f"строка {it['row']} ({it['model']}): нет {', '.join(it['missing'])}")
    missing += [f"(необязательно) ID кабинета {'WB' if mp=='wb' else 'Ozon'} в описании" for mp in mps if mp not in cab]
    missing += ["фото автомобилей от дилера (5–8 на модель) или разрешение брать с сайта бренда",
                "логотип дилера", "подарки и условия покупки (если есть)", "реальные отзывы / рейтинг кабинета"]
    models = sorted({f"{s.get('Модель')}" for s in (stock or {}).get("skus", [])})
    order = {"id": oid, "folder": fname, "source": "kaiten", "kaiten_id": card["id"], "kaiten_url": f"https://{E['KAITEN_DOMAIN']}/space/657224/boards/card/{card['id']}",
             "dealer": dealer, "brand": brand, "marketplaces": mps, "cabinets": cab, "task": task, "description": card.get("description"),
             "files": files, "models": models, "sku_count": len((stock or {}).get("skus", [])),
             "units": sum(int(s.get("Кол-во") or 0) for s in (stock or {}).get("skus", [])),
             "pricing": {"source": "dealer_file" if stock else "unknown"}, "missing": missing, "type": "new"}
    json.dump({"order": order, "skus": (stock or {}).get("skus", [])}, open(os.path.join(folder, "00 От дилера", "заявка_kaiten.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return order

def _write(method, path, body):
    if E.get("KAITEN_WRITE") != "1":
        raise SystemExit("Запись в Kaiten выключена: поставьте KAITEN_WRITE=1 в .env после разрешения CPO")
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method=method,
        headers={"Authorization": f"Bearer {E['KAITEN_TOKEN']}", "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read() or b"{}")

def initiator(card_id):
    """Инициатор задачи = автор карточки (owner). Возвращает '@username' для упоминания в Kaiten."""
    try:
        o = api(f"/cards/{card_id}").get("owner") or {}
        return f"@{o['username']}" if o.get("username") else ""
    except Exception: return ""
def comment(card_id, text, mention=False):
    if not text.startswith(BOT): text = f"{BOT} {text}"
    if mention:
        who = initiator(card_id)
        if who: text = f"{who} {text}"
    return _write("POST", f"/cards/{card_id}/comments", {"text": text})
def move(card_id, col): return _write("PATCH", f"/cards/{card_id}", {"column_id": COLS.get(col, col)})
def move_done(card_id): return move(card_id, "done")

def attach(card_id, path):
    if E.get("KAITEN_WRITE") != "1": raise SystemExit("Запись в Kaiten выключена")
    import uuid, mimetypes
    b = uuid.uuid4().hex; name = os.path.basename(path)
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename*=UTF-8''{urllib.parse.quote(name)}\r\n"
            f"Content-Type: {mimetypes.guess_type(path)[0] or 'application/octet-stream'}\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"{BASE}/cards/{card_id}/files", data=body, method="PUT",
        headers={"Authorization": f"Bearer {E['KAITEN_TOKEN']}", "Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=120) as r: return json.loads(r.read())

def is_bot(text): return BOT in (text or "")[:160]  # наши комментарии (в т.ч. с @упоминанием в начале)

def human_after_bot(card_id):
    """Комментарии людей после последнего комментария конвейера (ответы на вопросы, правки)."""
    cms = sorted(api(f"/cards/{card_id}/comments"), key=lambda m: m.get("created", ""))
    last = max([i for i, m in enumerate(cms) if is_bot(m.get("text"))], default=-1)
    return [{"text": m.get("text", ""), "author": (m.get("author") or {}).get("full_name"), "created": m.get("created")}
            for m in cms[last + 1:] if not is_bot(m.get("text"))] if last >= 0 else []

def support_requests(days=3):
    """Обращения сотрудников: комментарий человека, начинающийся с «Поддержка:», после последнего комментария конвейера — в любой колонке доски, по карточкам, изменённым за последние days дней."""
    since = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).isoformat()
    out = []
    for c in api(f"/cards?board_id={BOARD_ID}&condition=1&limit=200"):
        if (c.get("updated") or "") < since: continue
        for h in human_after_bot_or_all(c["id"]):
            if re.match(r"\s*(@\S+\s+)*поддержка\s*[:\-–]", h["text"] or "", re.I):
                out.append({"kaiten_id": c["id"], "title": c["title"], "column_id": c.get("column_id"), **h})
    return out

def human_after_bot_or_all(card_id):
    """Комментарии людей после последнего комментария конвейера; если конвейер ещё не писал — все комментарии людей."""
    cms = sorted(api(f"/cards/{card_id}/comments"), key=lambda m: m.get("created", ""))
    last = max([i for i, m in enumerate(cms) if is_bot(m.get("text"))], default=-1)
    return [{"text": m.get("text", ""), "author": (m.get("author") or {}).get("full_name"), "created": m.get("created")}
            for m in cms[last + 1:] if not is_bot(m.get("text"))]

def review_status():
    """«Согласовано» = approve, «Доработка» = revise (+ комментарии людей), «В работе» с ответами людей после вопроса конвейера = replies."""
    out = {"approved": [], "rework": [], "replies": [], "publish": []}
    for key, col in (("approved", COL_APPROVED), ("rework", COL_REWORK), ("replies", COL_WORK), ("publish", COL_PUBLISH)):
        for c in api(f"/cards?board_id={BOARD_ID}&column_id={col}&condition=1&limit=100"):
            if c.get("column_id") != col: continue
            item = {"kaiten_id": c["id"], "title": c["title"], "moved_at": c.get("column_changed_at")}
            if key in ("rework", "replies"):
                hs = human_after_bot(c["id"])
                if key == "replies" and not hs: continue
                item["note"] = "\n".join(h["text"] for h in hs) if hs else ""
                item["note_author"] = hs[-1]["author"] if hs else ""
            out[key].append(item)
    # правки комментарием без переноса: задача «На согласовании», люди написали после пакета → это доработка
    for c in api(f"/cards?board_id={BOARD_ID}&column_id={COL_REVIEW}&condition=1&limit=100"):
        if c.get("column_id") != COL_REVIEW: continue
        hs = [h for h in human_after_bot(c["id"]) if not re.match(r"\s*(@\S+\s+)*поддержка\s*[:\-–]", h["text"] or "", re.I)]
        if hs: out["rework"].append({"kaiten_id": c["id"], "title": c["title"], "moved_at": c.get("column_changed_at"), "in_review": True,
                                     "note": "\n".join(h["text"] for h in hs), "note_author": hs[-1]["author"]})
    return out

if __name__ == "__main__":
    a = sys.argv
    if "--board" in a:  # список задач доски для пульта: id, название, колонка
        names = {COL_WORK: "В работе", COL_REVIEW: "На согласовании", COL_REWORK: "Доработка", COL_APPROVED: "Согласовано", COL_PUBLISH: "Отправить на маркетплейсы", COL_DONE: "Готово"}
        out = []
        for c in api(f"/cards?board_id={BOARD_ID}&condition=1&limit=200"):
            if c.get("column_id") == COL_DONE: continue
            out.append({"id": c["id"], "title": c.get("title", ""), "column": names.get(c.get("column_id"), "Очередь")})
        print(json.dumps(out, ensure_ascii=False)); sys.exit()
    if "--comment" in a: i = a.index("--comment"); print(json.dumps(comment(int(a[i+1]), a[i+2]), ensure_ascii=False)[:200]); sys.exit()
    if "--ask" in a:  # вопрос инициатору задачи (с упоминанием); ответ — комментарием в задаче или в чате на пульте
        i = a.index("--ask"); print(json.dumps(comment(int(a[i+1]), "Вопрос: " + a[i+2] + " Ответьте комментарием в этой задаче.", mention=True), ensure_ascii=False)[:200]); sys.exit()
    if "--who" in a: print(initiator(int(a[a.index("--who")+1]))); sys.exit()
    if "--move" in a: i = a.index("--move"); print(json.dumps(move(int(a[i+1]), a[i+2]), ensure_ascii=False)[:200]); sys.exit()
    if "--done" in a: i = a.index("--done"); print(json.dumps(move_done(int(a[i+1])), ensure_ascii=False)[:200]); sys.exit()
    if "--attach" in a: i = a.index("--attach"); [print(attach(int(a[i+1]), f)["url"]) for f in a[i+2:]]; sys.exit()
    if "--package" in a:  # пакет на согласование: файл + комментарий + колонка «На согласовании»
        i = a.index("--package"); cid, pdf = int(a[i+1]), a[i+2]; attach(cid, pdf)
        comment(cid, "Пакет на согласование готов (файл прикреплён) — прошу согласовать. Всё верно — перенесите задачу в «Согласовано». Нужны правки — напишите их комментарием и перенесите в «Доработка».", mention=True)
        move(cid, "review"); print("ok"); sys.exit()
    if "--deliver" in a:  # выдача Excel: файлы + комментарий; --final переносит в «Готово»
        i = a.index("--deliver"); cid = int(a[i+1]); files = [f for f in a[i+2:] if f not in ("--final", "--to-publish")]
        for f in files: attach(cid, f)
        if "--to-publish" in a:  # CPO 13.11: менеджер проверяет и сам переносит в «Отправить на маркетплейсы» → публикация по API
            comment(cid, "Excel-выгрузки готовы и прикреплены: " + ", ".join(os.path.basename(f) for f in files) + ". Проверьте карточки и Excel. Всё верно — перенесите задачу в «Отправить на маркетплейсы»: конвейер опубликует карточки в кабинет по API и напишет итог сюда. Нужны правки — напишите комментарием и перенесите в «Доработка». Цены не заполняем.", mention=True)
            move(cid, "review"); print("ok"); sys.exit()
        comment(cid, "Excel-выгрузки готовы и прикреплены: " + ", ".join(os.path.basename(f) for f in files) + ". Цены не заполнены — их ставит техподдержка; что проверить перед загрузкой — в файле «Перед загрузкой».", mention=True)
        move(cid, "done" if "--final" in a else "work"); print("ok"); sys.exit()
    if "--card" in a:
        cards = [api(f"/cards/{a[a.index('--card')+1]}")]
    else:
        lst = [c for c in api(f"/cards?board_id={BOARD_ID}&column_id={COL_WORK}&condition=1&limit=100") if c.get("column_id") == COL_WORK]
        cards = [api(f"/cards/{c['id']}") for c in lst]
    rs = review_status(); sup = support_requests()
    sup_ids = {(s["kaiten_id"], s["created"]) for s in sup}
    rs["replies"] = [r for r in rs["replies"] if not all(re.match(r"\s*(@\S+\s+)*поддержка\s*[:\-–]", x, re.I) for x in (r.get("note") or "").split("\n") if x.strip())]
    taken = [intake(c) for c in cards]
    res = {"new": [o for o in taken if not o.get("known")], "in_work": [{"kaiten_id": o.get("kaiten_id"), "id": o.get("id"), "folder": o.get("folder")} for o in taken if o.get("known")], **rs, "support": sup}
    if "--brief" in a:  # для опросов: только kaiten_id по спискам + дневной лимит (экономия контекста; полный вывод — без флага)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import daily_limit
        q = daily_limit.status(); out = {k: [x.get("kaiten_id") for x in v] for k, v in res.items()}
        out["quota"] = {"used": q["used"], "left": q["left"]}; print(json.dumps(out, ensure_ascii=False)); sys.exit()
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
