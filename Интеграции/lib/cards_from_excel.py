#!/usr/bin/env python3
"""cards.json из готового Excel Ozon (наш или дилера) — для переноса старых заказов на lib и для заказов «по Excel дилера».

  python3 Интеграции/lib/cards_from_excel.py "<папка заказа>" "<Ozon.xlsx>" [--theme Светлый|Тёмный]

Оснащение (eq) берётся из «01 Паспорт модели/positions.json», папка слайдов — по ссылке главного фото через s3_map.
"""
import argparse, json, re, sys
from pathlib import Path

INT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(INT))
from excel_check import Sheet, num, load_positions, match_pos  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order")
    ap.add_argument("xlsx")
    ap.add_argument("--theme", default="Светлый")
    a = ap.parse_args()
    od = Path(a.order)
    sh = Sheet(Path(a.xlsx))
    dark = a.theme.lower().startswith(("тёмн", "темн"))
    mp = od / "06 Excel" / "_скрипты" / f"s3_map{'_dark' if dark else ''}.json"
    rev = {u: k for k, u in json.loads(mp.read_text(encoding="utf-8")).items()} if mp.exists() else {}
    pos = load_positions(Path(a.xlsx))
    g = lambda i, n: sh.get(i, sh.find(n))
    cards = []
    for i in sh.rows:
        full = str(g(i, "Комплектация автомобиля") or "")
        vol = num(re.search(r"(\d[.,]\d)\s*л", full).group(1)) if re.search(r"(\d[.,]\d)\s*л", full) else None
        year = (re.findall(r"(20\d\d)", full) or re.findall(r"(20\d\d)", str(g(i, "Артикул"))) or [""])[-1]
        W = num(g(i, "Вес в упаковке, г"))
        url = str(g(i, "Ссылка на главное фото") or "").strip()
        rel = rev.get(url, "")
        p = match_pos(pos, g(i, "Марка автомобиля"), g(i, "Модель автомобиля"), g(i, "Комплектация"), year) if pos else None
        tn = re.match(r"\d{10}", str(g(i, "ТН ВЭД коды ЕАЭС") or ""))
        rich = g(i, "Rich-контент JSON")
        cards.append({
            "article": str(g(i, "Артикул")).strip(), "title": g(i, "Название товара"),
            "brand": g(i, "Бренд"), "model": g(i, "Модель автомобиля"), "trim": g(i, "Комплектация") or full.split(",")[0],
            "year": int(year) if year else None, "volume_l": vol[0] if vol else None,
            "hp": int(num(g(i, "Мощность двигателя, л.с."))[0]) if num(g(i, "Мощность двигателя, л.с.")) else None,
            "kpp": g(i, "Коробка передач"), "drive": g(i, "Привод"), "engine": g(i, "Тип двигателя"), "body": g(i, "Кузов автомобиля"),
            "color": g(i, "Название цвета"), "color_base": g(i, "Цвет товара"),
            "weight_kg": round(W[0] / 1000) if W and W[0] > 10000 else (W[0] if W else None),
            "dims_mm": [int(num(g(i, k))[0]) for k in ("Длина упаковки, мм", "Ширина упаковки, мм", "Высота упаковки, мм")] if all(num(g(i, k)) for k in ("Длина упаковки, мм", "Ширина упаковки, мм", "Высота упаковки, мм")) else None,
            "tnved": tn.group(0) if tn else None, "annotation": g(i, "Аннотация"),
            "rich": json.loads(rich) if rich and str(rich).startswith("{") else rich,
            "hashtags": g(i, "#Хештеги"), "group": g(i, "Объединить в похожие товары"),
            "slides": str(Path(rel).parent) if rel else "", "cover": "01B" if "01B" in rel else "01A",
            "eq": p["eq"] if p else []})
    out = od / "05 Тексты" / "cards.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"cards": cards}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"cards": len(cards), "no_slides": sum(1 for c in cards if not c["slides"]), "no_eq": sum(1 for c in cards if not c["eq"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
