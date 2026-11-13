#!/usr/bin/env python3
"""Справочник Ozon (категория «Автомобиль») из Excel-шаблона: марки → модели → комплектации + списки значений полей.
  --refresh <шаблон.xlsx>      пересобрать справочник из свежего шаблона Ozon
  --brand Haval                модели марки
  --model Haval Jolion         комплектации модели
  --match "Haval|F7x|Техно + / Tech Plus|2.0|2026"   точное значение «Комплектация автомобиля» из справочника
  --field "Коробка передач"    допустимые значения поля
"""
import sys, os, re, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(ROOT, "Специалист по формированию выгрузок excel для МП", "Справочник Ozon")
JS = os.path.join(KB, "ozon_dict.json")

def refresh(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    hdr = [c.value for c in wb["Шаблон"][2]]
    def vals(n):
        out = []
        for title, coord in wb.defined_names[n].destinations:
            cells = wb[title][coord]
            if not isinstance(cells, tuple): cells = ((cells,),)
            for row in cells:
                for c in (row if isinstance(row, tuple) else (row,)):
                    if c.value not in (None, ""): out.append(str(c.value))
        return out
    names = list(wb.defined_names)
    brands = {}
    t = wb["v_Шаблон_T"]; row0 = [c.value for c in t[1]]; row1 = [c.value for c in t[2]]
    for b, rn in zip(row0, row1):
        if b and rn and rn in names:
            brands[str(b)] = {m: [] for m in vals(rn)}
    r27 = {n[5:]: n for n in names if n.startswith("r_27_")}
    norm = lambda s: re.sub(r"[^0-9a-zа-яё]", "_", s.lower())
    r27n = {norm(k): v for k, v in r27.items()}
    for b, models in brands.items():
        for m in models:
            n = r27.get(m) or r27n.get(norm(m))
            if n: models[m] = vals(n)
    fields = {}
    for n in names:
        mm = re.fullmatch(r"name(\d+)", n)
        if mm and int(mm.group(1)) < len(hdr) and hdr[int(mm.group(1))]:
            fields[str(hdr[int(mm.group(1))]).rstrip("*")] = vals(n)
    os.makedirs(KB, exist_ok=True)
    data = {"source": os.path.basename(path), "brands": brands, "fields": fields}
    json.dump(data, open(JS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return data

def load(): return json.load(open(JS, encoding="utf-8"))

def _n(s): return re.sub(r"\s+", " ", re.sub(r"[^0-9a-zа-яё+.]", " ", str(s).lower())).strip()

def find_brand(d, b):
    for k in d["brands"]:
        if _n(k) == _n(b) or _n(k).replace(" ", "") == _n(b).replace(" ", ""): return k
    return None

def find_model(d, b, m):
    ms = d["brands"].get(b) or {}
    for k in ms:
        if _n(k).replace(" ", "") == _n(m).replace(" ", ""): return k
    return None

def match(b, m, comp, vol, year):
    """Лучшее значение «Комплектация автомобиля»: совпадение названия (рус/англ, любая часть через «/»), объёма и года."""
    d = load(); B = find_brand(d, b)
    if not B: return {"ok": False, "why": f"марки «{b}» нет в справочнике"}
    M = find_model(d, B, m)
    if not M: return {"ok": False, "brand": B, "why": f"модели «{m}» нет у {B}", "models": list(d["brands"][B])}
    opts = d["brands"][B][M]
    vol = str(vol).replace(",", ".") if vol else ""; year = str(year) if year else ""
    names = [_n(x) for x in re.split(r"/", str(comp))] if comp else []
    best = []
    for o in opts:
        mm = re.match(r"(.+?),\s*([\d.]+)\s*л,\s*(\d{4})\s*г\.?", o)
        if not mm: continue
        oname, ovol, oyear = _n(mm.group(1)), mm.group(2), mm.group(3)
        score = 0
        if year and oyear == year: score += 2
        if vol and ovol == vol: score += 2
        if names and any(nm and (nm == oname or nm.replace(" ", "") == oname.replace(" ", "")) for nm in names): score += 4
        elif names and any(nm and (nm in oname or oname in nm) for nm in names): score += 2
        best.append((score, o))
    best.sort(key=lambda x: -x[0])
    top = [o for s, o in best if best and s == best[0][0]]
    exact = bool(best) and best[0][0] >= 8
    if exact and len(top) > 1:  # дубли написания в справочнике Ozon («Техно+» / «Техно +») — берём ближе к написанию дилера
        raw = [x.strip().lower() for x in str(comp).split("/")]
        top.sort(key=lambda o: 0 if any(o.lower().startswith(r + ",") for r in raw) else 1)
        if len({_n(x).replace(" ", "") for x in top}) == 1: top = top[:1]
    return {"ok": exact, "brand": B, "model": M, "value": top[0] if exact and len(top) == 1 else None,
            "candidates": top[:5], "why": "" if exact else "нет точного совпадения названия+объёма+года — выбрать вручную или ближайшее"}

if __name__ == "__main__":
    a = sys.argv
    if "--refresh" in a:
        d = refresh(a[a.index("--refresh") + 1]); print(json.dumps({"brands": len(d["brands"]), "models": sum(len(v) for v in d["brands"].values()), "fields": list(d["fields"])}, ensure_ascii=False))
    elif "--brand" in a:
        d = load(); B = find_brand(d, a[a.index("--brand") + 1]); print(json.dumps(list(d["brands"].get(B, {})), ensure_ascii=False))
    elif "--model" in a:
        i = a.index("--model"); d = load(); B = find_brand(d, a[i + 1]); M = find_model(d, B, a[i + 2]) if B else None
        print(json.dumps(d["brands"][B][M] if M else [], ensure_ascii=False, indent=0))
    elif "--match" in a:
        p = (a[a.index("--match") + 1].split("|") + [""] * 5)[:5]; print(json.dumps(match(*p), ensure_ascii=False))
    elif "--field" in a:
        print(json.dumps(load()["fields"].get(a[a.index("--field") + 1], []), ensure_ascii=False))
    else: print(__doc__)
