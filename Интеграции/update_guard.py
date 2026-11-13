#!/usr/bin/env python3
"""Узел О5-контроль (тип заказа «Обновление карточек», CPO 02.11.2026): сверка новых карточек со снимком «было» — кодом, не моделью.
  python3 update_guard.py "<папка заказа>"
Вход: «00 Текущие карточки/*.snapshot.json» (из mp_export.py) и «05 Тексты/new_cards.json»:
  {"items": [{"article": "...", "mp_id": 123, "changes": {"name": "...", "description": "...", "images": [...], "rich": "...",
              "attributes": {"Характеристика": "значение"}}, "reasons": {"name": "почему", ...}}]}
Проверяет: артикул и ID на МП есть в снимке и совпадают; меняются только поля из «Обновить: …» задачи;
неизменяемые (артикул, ID, штрихкоды, цены, SKU, остатки) не трогаются; у каждого изменения есть причина; нет пустых значений.
Пишет «05 Тексты/Было-стало.xlsx» (артикул, поле, было, стало, причина). Код выхода 1 при нарушениях."""
import glob, json, os, sys
INT = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(INT)
FIELD = {"photos": "images", "names": "name", "description": "description", "rich": "rich", "attributes": "attributes"}
IMMUTABLE = {"article", "mp_id", "sku", "barcodes", "price", "old_price", "stocks", "imt_id"}
RU = {"images": "Фото", "name": "Название", "description": "Описание", "rich": "Рич-контент", "attributes": "Характеристики"}

def short(v, n=1500):
    s = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v or "")
    return s if len(s) <= n else s[:n] + "…"

def check(folder):
    o = json.load(open(os.path.join(folder, "00 От дилера", "заявка_kaiten.json"), encoding="utf-8"))["order"]
    allowed = {FIELD[s] for s in o.get("update_scope", []) if s in FIELD}
    snap = {}
    for f in glob.glob(os.path.join(folder, "00 Текущие карточки", "*.snapshot.json")):
        for x in json.load(open(f, encoding="utf-8"))["items"]: snap[str(x["article"])] = x
    new = json.load(open(os.path.join(folder, "05 Тексты", "new_cards.json"), encoding="utf-8"))
    bad, rows, seen = [], [], set()
    if not allowed: bad.append("в задаче не указано «Обновить: …» — менять нечего")
    for it in new.get("items", []):
        a = str(it.get("article")); ch = it.get("changes") or {}; why = it.get("reasons") or {}
        if a in seen: bad.append(f"{a}: артикул дважды")
        seen.add(a); was = snap.get(a)
        if not was: bad.append(f"{a}: нет в выгрузке кабинета — новые артикулы в обновлении запрещены"); continue
        if str(it.get("mp_id")) != str(was.get("mp_id")): bad.append(f"{a}: ID на МП {it.get('mp_id')} ≠ {was.get('mp_id')} в кабинете")
        for k in ch:
            if k in IMMUTABLE: bad.append(f"{a}: поле «{k}» неизменяемое")
            elif k not in allowed: bad.append(f"{a}: «{RU.get(k, k)}» не входит в «Обновить» задачи ({', '.join(RU.get(x, x) for x in sorted(allowed)) or 'пусто'})")
        for k, v in ch.items():
            if k in IMMUTABLE or k not in allowed: continue
            if v in (None, "", [], {}): bad.append(f"{a}: пустое значение «{RU.get(k, k)}»"); continue
            if not why.get(k): bad.append(f"{a}: нет причины изменения «{RU.get(k, k)}»")
            if k == "attributes":
                for an, av in v.items():
                    if str(av) != str(was["attributes"].get(an, "")):
                        rows.append([a, f"Характеристика: {an}" + ("" if an in was["attributes"] else " (новое поле)"), short(was["attributes"].get(an, "")), short(av), why.get(k, "")])
            elif short(v) != short(was.get(k)):
                rows.append([a, RU.get(k, k), short(was.get(k)), short(v), why.get(k, "")])
    if o.get("articles"):
        miss = [x for x in o["articles"] if x not in seen and not any(x.lower() in (snap.get(s, {}).get("name") or "").lower() for s in seen)]
        if miss: bad.append(f"артикулы из задачи без новых карточек: {', '.join(miss)}")
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Было → стало"; ws.append(["Артикул", "Поле", "Было", "Стало", "Причина"])
    for r in rows: ws.append(r)
    wb.save(os.path.join(folder, "05 Тексты", "Было-стало.xlsx"))
    return {"карточек": len(seen), "изменений": len(rows), "нарушений": len(bad), "нарушения": bad[:40], "файл": "05 Тексты/Было-стало.xlsx"}

if __name__ == "__main__":
    f = sys.argv[1]; f = f if os.path.isabs(f) else os.path.join(ROOT, "00 Заказы", f)
    r = check(f); print(json.dumps(r, ensure_ascii=False, indent=1)); sys.exit(1 if r["нарушений"] else 0)
