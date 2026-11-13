#!/usr/bin/env python3
"""Каталог моделей E.Car: «Каталог моделей/Каталог.xlsx».
  python3 "Интеграции/catalog.py" --wb <nm_id> [<nm_id> ...]   — добавить/обновить ТТХ из карточек WB
  python3 "Интеграции/catalog.py" --json <файл.json>          — добавить строки из JSON (паспорт модели, официальный сайт)
  python3 "Интеграции/catalog.py" --find "<БРЕНД | МОДЕЛЬ | КОМПЛЕКТАЦИЯ | ГОД>"  — найти строку
  python3 "Интеграции/catalog.py" --match "<папка заказа>"   — сопоставить каждую позицию остатков со строкой каталога (уровень модификации)
Ключ — «БРЕНД | МОДЕЛЬ | КОМПЛЕКТАЦИЯ | ГОД», а для позиций с модификацией — «… | ГОД | <объём> <КПП> <привод> <л.с.>» (верхний регистр).
Карточка товара = позиция (модель + комплектация + модификация + год): ТТХ в ней только точные, без диапазонов."""
import os, sys, json, re, datetime, urllib.request
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "Каталог моделей", "Каталог.xlsx")
COLS = ["Ключ", "Бренд", "Модель", "Поколение", "Комплектация", "Год", "Тип двигателя", "Объём, л", "Мощность, л.с.", "Момент, Н·м",
        "КПП", "Привод", "Кузов", "Мест", "Дверей", "Д×Ш×В, мм", "Клиренс, мм", "Расход, л/100 км", "Масса, кг", "Диски, дюйм", "Фары",
        "Салон", "Оснащение", "Цвета", "Страна", "Гарантия", "Интервал ТО", "Источник", "Тип источника", "Дата", "Статус", "Модификация"]
WBMAP = {"Модель автомобиля": "Модель", "Год выпуска": "Год", "Тип двигателя": "Тип двигателя", "Поколение": "Поколение",
         "Объем двигателя (л)": "Объём, л", "Мощность двигателя (л.с.)": "Мощность, л.с.", "КПП": "КПП", "Привод": "Привод", "Кузов": "Кузов",
         "Количество дверей (шт)": "Дверей", "Страна производства": "Страна", "Салон": "Салон", "Диаметр диска (дюймы)": "Диски, дюйм",
         "Тип фар": "Фары", "Комплектация": "Комплектация", "Количество мест (шт.)": "Мест", "Вес (кг)": "Масса, кг"}
EQUIP = ("Особенности мультимедии", "Особенности автомобиля", "Особенности автомобильных сидений", "Установленное дополнительное оборудование")

def load():
    if os.path.exists(PATH):
        wb = openpyxl.load_workbook(PATH)
        ws = wb["Модели"]
        if ws.cell(1, len(COLS)).value != COLS[-1]: ws.cell(1, len(COLS)).value = COLS[-1]  # колонка «Модификация» (с 23.10.2026)
    else:
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Модели"; ws.append(COLS)
        for c in ws[1]: c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="E6EBFB"); c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"
        for i, col in enumerate(COLS, 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 60 if col == "Оснащение" else 16
        wb.create_sheet("Расхождения").append(["Ключ", "Поле", "Было", "Стало", "Источник было", "Источник стало", "Дата"])
    return wb

def upsert(rec):
    wb = load(); ws = wb["Модели"]; diff = wb["Расхождения"]
    rec["Ключ"] = rec.get("Ключ") or (" | ".join(str(rec.get(k, "")).upper().strip() for k in ("Бренд", "Модель", "Комплектация", "Год"))
                                      + (f" | {str(rec['Модификация']).upper().strip()}" if rec.get("Модификация") else ""))
    rec.setdefault("Дата", datetime.date.today().isoformat())
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, 1).value == rec["Ключ"]:
            for i, col in enumerate(COLS, 1):
                old, new = ws.cell(r, i).value, rec.get(col)
                if new in (None, ""): continue
                if old not in (None, "") and str(old) != str(new) and col not in ("Источник", "Тип источника", "Дата", "Статус", "Оснащение"):
                    diff.append([rec["Ключ"], col, old, new, ws.cell(r, COLS.index("Источник") + 1).value, rec.get("Источник"), rec["Дата"]])
                    # официальный источник важнее маркетплейса
                    if rec.get("Тип источника") == "МП" and ws.cell(r, COLS.index("Тип источника") + 1).value == "официальный": continue
                ws.cell(r, i).value = new
            wb.save(PATH); return "обновлено"
    ws.append([rec.get(c) for c in COLS]); wb.save(PATH); return "добавлено"

def wb_card(nm):
    vol, part = nm // 100000, nm // 1000
    for host in [f"basket-{i:02d}.wbbasket.ru" for i in range(1, 41)] + [f"alm-basket-cdn-0{i}.geobasket.net" for i in range(1, 5)]:
        try:
            req = urllib.request.Request(f"https://{host}/vol{vol}/part{part}/{nm}/info/ru/card.json", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r: return json.loads(r.read())
        except Exception: pass
    raise SystemExit(f"Карточка WB {nm} не найдена")

def from_wb(nm):
    j = wb_card(nm); o = {x["name"]: x["value"] for x in j.get("options", [])}
    rec = {"Бренд": (j.get("selling") or {}).get("brand_name", "").upper()}
    for k, v in WBMAP.items():
        if k in o: rec[v] = re.sub(r"\s*(л|лс|шт\.|кг)$", "", str(o[k])).strip()
    rec["Оснащение"] = "; ".join(o[k] for k in EQUIP if k in o)
    rec["Цвета"] = o.get("Название цвета") or o.get("Цвет автомобиля")
    rec.update({"Источник": f"WB {nm}: {j.get('imt_name')}", "Тип источника": "МП", "Статус": "только МП — сверить с официальным сайтом"})
    return rec

def match_order(folder):
    """Каждая позиция остатков заказа → строка каталога уровня модификации. Возвращает найденные и недостающие позиции."""
    import glob
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kaiten_sync as ks
    base = os.path.join(ROOT, "00 Заказы", folder)
    order = json.load(open(os.path.join(base, "00 От дилера", "заявка_kaiten.json"), encoding="utf-8"))
    brand = (order["order"].get("brand") or "").upper()
    stock = None
    for f in glob.glob(os.path.join(base, "00 От дилера", "*.xlsx")):
        try: stock = ks.read_stock(f)
        except Exception: stock = None
        if stock and stock.get("skus"): break
    rows = [dict(zip(COLS, r)) for r in load()["Модели"].iter_rows(min_row=2, values_only=True)]
    norm = lambda s: re.sub(r"[^0-9A-ZА-ЯЁ.]", "", str(s or "").upper())
    out, seen = {"found": [], "missing": []}, set()
    for s in (stock or {}).get("skus", []):
        pm = ks.parse_mod(s.get("Модификация"))
        mod = " ".join(str(x) for x in (pm.get("Объём, л"), pm.get("КПП"), pm.get("Привод"), f"{pm['Мощность, л.с.']} л.с." if pm.get("Мощность, л.с.") else None) if x).upper()
        comps = [norm(c) for c in str(s.get("Комплектация (рус)") or "").split("/")]
        pos = f"{brand} | {str(s.get('Модель')).upper()} | {s.get('Комплектация (рус)')} | {s.get('Год')} | {mod}"
        if pos in seen: continue
        seen.add(pos)
        cand = [r for r in rows if norm(r["Модель"]) == norm(s.get("Модель")) and str(r["Год"]) == str(s.get("Год"))
                and norm(r["Комплектация"]) in comps and (r.get("Модификация") or "").upper() == mod]
        (out["found"] if cand else out["missing"]).append({"позиция": pos, "ТТХ дилера": pm, "кол-во цветов": 1, "ключ каталога": cand[0]["Ключ"] if cand else None})
    return out

if __name__ == "__main__":
    a = sys.argv
    if "--wb" in a:
        for nm in a[a.index("--wb") + 1:]: r = from_wb(int(nm)); print(upsert(r), r.get("Бренд"), r.get("Модель"), r.get("Комплектация"), r.get("Год"))
    elif "--json" in a:
        for r in json.load(open(a[a.index("--json") + 1], encoding="utf-8")): print(upsert(r), r.get("Модель"))
    elif "--match" in a:
        r = match_order(a[a.index("--match") + 1]); print(json.dumps({"найдено": len(r["found"]), "нет в каталоге": len(r["missing"]), **r}, ensure_ascii=False, indent=1, default=str))
    elif "--find" in a:
        key = a[a.index("--find") + 1].upper(); ws = load()["Модели"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            if key in str(row[0]): print(json.dumps(dict(zip(COLS, row)), ensure_ascii=False, default=str))
