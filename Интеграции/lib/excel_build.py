#!/usr/bin/env python3
"""Узел 10 — Excel Ozon и WB из единого файла заказа «05 Тексты/cards.json» (CPO 13.11, вместо 13 копий build_excel.py).

  python3 Интеграции/lib/excel_build.py "<папка заказа>" [--theme Светлый|Тёмный] [--mp ozon,wb] [--name "<дилер>"]

cards.json — один источник правды для Excel и публикации (его пишет узел 5–7 заказа):
{"cards": [{
  "article": "TENET_T7_Престиж_1-6T-DCT-FWD_белый_2026",   "title": "…", "title_wb": "…" (необяз.),
  "brand": "TENET", "model": "T7", "trim": "Престиж", "mod": "1.6T DCT FWD", "year": 2026, "volume_l": 1.6, "hp": 150,
  "kpp": "Робот", "drive": "Передний", "engine": "Бензин", "body": "Кроссовер",
  "color": "Огненно-красный", "color_base": "красный" (необяз. — подберётся),
  "weight_kg": 1580, "dims_mm": [4500, 1860, 1700],  "tnved": "8703231981" (необяз.),
  "annotation": "…", "rich": {…} | "строка JSON", "hashtags": "…" (необяз.), "group": "…" (необяз.),
  "slides": "<путь папки карточки внутри «02 Слайды/<тема>/»>", "cover": "01A" | "01B",
  "eq": ["оснащение комплектации…"]  — для опций Ozon (салон, комфорт, безопасность…)
}]}
Фото — из «06 Excel/_скрипты/s3_map[_dark].json» (lib/upload.py). Цены не заполняются (пост 8 на холде).
После сборки сразу запускается excel_check.py; файл выдаётся, только если ошибок 0.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

import openpyxl

INT = Path(__file__).resolve().parent.parent
ROOT = INT.parent
sys.path.insert(0, str(INT))
from excel_check import options_for, OZON_OPTIONS  # noqa: E402

TPL_OZ = ROOT / "Специалист по формированию выгрузок excel для МП" / "Автомобиль_22.10.2026.xlsx"
TPL_WB = ROOT / "Специалист по формированию выгрузок excel для МП" / "22.10.2026_07.02_Автомобили новые.xlsx"
MID = ["02_почему", "03_характеристики", "04_салон", "05_условия", "06_дилер", "07_как_купить", "08_чат"]
BASE = [("серебр", "серебристый"), ("бел", "белый"), ("черн", "черный"), ("сер", "серый"), ("син", "синий"),
        ("голуб", "голубой"), ("зелен", "зеленый"), ("красн", "красный"), ("оранж", "оранжевый"), ("коричн", "коричневый"),
        ("беж", "бежевый"), ("песоч", "бежевый"), ("фиолет", "фиолетовый"), ("желт", "желтый"), ("золот", "золотой"), ("бордов", "бордовый")]


def base_color(c):
    c = (c or "").lower().replace("ё", "е")
    return next((v for k, v in BASE if k in c), "")


def od(*a):
    r = subprocess.run([sys.executable, str(INT / "ozon_dict.py"), *a], capture_output=True, text=True, cwd=ROOT)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {}


def kpp_ozon(k):
    k = (k or "").lower()
    if "dct" in k or "робот" in k or "dht" in k:
        return "Робот"
    if "cvt" in k or "вариат" in k:
        return "Вариатор"
    if "mt" in k.split() or "механ" in k:
        return "Механическая"
    if "at" in k.split() or "автомат" in k or "редуктор" in k:
        return "Автоматическая"
    return k.capitalize() or None


def tnved(card, valid):
    if card.get("tnved"):
        return next((v for v in valid if v.startswith(str(card["tnved"]))), None)
    eng, vol = (card.get("engine") or "").lower(), float(card.get("volume_l") or 0)
    pref = (["870380"] if "электр" in eng else ["870360", "870340", "870370"] if "гибрид" in eng
            else ["8703221099"] if 0 < vol <= 1.5 else ["8703231981", "870323"] if vol <= 3.0 and vol else [])
    return next((v for p in pref for v in valid if v.startswith(p)), None)


def clear(ws, first=5):
    for r in range(first, ws.max_row + 1):
        for j in range(1, ws.max_column + 1):
            ws.cell(r, j).value = None


def photos(card, s3):
    cov = card.get("cover", "01A")
    other = "01B" if cov == "01A" else "01A"
    names = [f"{cov}_обложка"] + MID + [f"{other}_обложка"]
    rel = card["slides"].strip("/")
    return [u for u in (s3.get(f"{rel}/{n}.jpg") for n in names) if u]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order")
    ap.add_argument("--theme", default="Светлый")
    ap.add_argument("--mp", default="ozon,wb")
    ap.add_argument("--name")
    a = ap.parse_args()
    od_ = Path(a.order)
    cards = json.loads((od_ / "05 Тексты" / "cards.json").read_text(encoding="utf-8"))["cards"]
    dark = a.theme.lower().startswith(("тёмн", "темн"))
    s3 = json.loads((od_ / "06 Excel" / "_скрипты" / f"s3_map{'_dark' if dark else ''}.json").read_text(encoding="utf-8"))
    name = a.name or od_.name.split("_")[0]
    sfx = "_тёмный" if dark else ""
    X = od_ / "06 Excel"
    out, report = [], {"cards": len(cards), "no_photo": [], "not_ozon": {}, "no_tnved": set(), "no_weight": set()}

    if "ozon" in a.mp:
        f = X / f"Ozon_{name}{sfx}.xlsx"
        shutil.copy(TPL_OZ, f)
        wb = openpyxl.load_workbook(f)
        ws = wb["Шаблон"]
        H = {str(ws.cell(2, j).value).strip(): j for j in range(1, ws.max_column + 1) if ws.cell(2, j).value}
        vr = list(wb["validation"].iter_rows(values_only=True))
        valid = lambda col: {str(r[H[col] - 1]).strip() for r in vr if H.get(col) and len(r) >= H[col] and r[H[col] - 1] not in (None, "")}
        tn_valid = sorted(valid("ТН ВЭД коды ЕАЭС*"))
        allowed = {c: valid(c) for c in OZON_OPTIONS if c in H}
        clear(ws)
        r = 5
        for c in cards:
            dm = od("--match", f"{c['brand']}|{c['model']}|{c['trim']}|{float(c.get('volume_l') or 0):.1f}|{c['year']}")
            if not dm.get("ok"):
                report["not_ozon"][f"{c['brand']} {c['model']} {c['trim']} {c['year']}"] = (dm.get("why") or "")[:80]
                continue
            ph = photos(c, s3)
            if len(ph) < 9:
                report["no_photo"].append(c["article"])
            D, W = c.get("dims_mm"), c.get("weight_kg")
            t = tnved(c, tn_valid)
            if not t:
                report["no_tnved"].add(f"{c['model']} {c.get('engine')} {c.get('volume_l')}")
            if not W:
                report["no_weight"].add(f"{c['model']} {c['trim']}")
            rich = c.get("rich")
            rich = json.dumps(rich, ensure_ascii=False, separators=(",", ":")) if isinstance(rich, (dict, list)) else rich
            v = {"№": r - 4, "Артикул*": c["article"], "Название товара": c["title"], "НДС, %*": "22", "Рассрочка": "Нет",
                 "Ускоренный сбор отзывов": "Нет", "ТН ВЭД коды ЕАЭС*": t,
                 "Вес в упаковке, г*": W and int(W * 1000), "Вес товара, г": W and int(W * 1000),
                 "Длина упаковки, мм*": D and D[0], "Ширина упаковки, мм*": D and D[1], "Высота упаковки, мм*": D and D[2],
                 "Ссылка на главное фото*": ph[0] if ph else None, "Ссылки на дополнительные фото": "\n".join(ph[1:]),
                 "Бренд*": c["brand"], "Марка автомобиля*": dm.get("brand") or c["brand"], "Модель автомобиля*": dm.get("model") or c["model"],
                 "Комплектация автомобиля*": dm.get("value"), "Комплектация": c["trim"], "Кузов автомобиля*": c.get("body"),
                 "Мощность двигателя, л.с.*": c.get("hp"), "Коробка передач*": kpp_ozon(c.get("kpp")),
                 "Цвет товара*": c.get("color_base") or base_color(c["color"]), "Название цвета": c["color"], "Тип*": "Автомобиль",
                 "#Хештеги": c.get("hashtags") or " ".join(["#" + c["brand"].lower(), "#" + re.sub(r"\W", "", (c["brand"] + c["model"]).lower()), "#новыйавтомобиль"]),
                 "Аннотация": c.get("annotation"), "Rich-контент JSON": rich,
                 "Объединить в похожие товары": c.get("group") or re.sub(r"\W+", "-", f"{c['brand']} {c['model']} {c['trim']} {c.get('mod', '')} {c['year']}").upper().strip("-"),
                 "Вид ПТС": "Электронный (ЭПТС)", "Тип двигателя": c.get("engine"), "Привод": c.get("drive"), "Руль": "Левый"}
            for col, vals in options_for(c.get("eq") or [], allowed).items():
                v[col] = ";".join(vals)
            for k, x in v.items():
                if k in H and x not in (None, ""):
                    ws.cell(r, H[k]).value = x
            r += 1
        wb.save(f)
        out.append(f)

    if "wb" in a.mp:
        f = X / f"WB_{name}{sfx}.xlsx"
        shutil.copy(TPL_WB, f)
        wb = openpyxl.load_workbook(f)
        ws = wb["Товары"]
        H = {str(ws.cell(3, j).value).strip(): j for j in range(1, ws.max_column + 1) if ws.cell(3, j).value}
        clear(ws)
        r = 5
        for c in cards:
            ph = photos(c, s3)
            D, W = c.get("dims_mm"), c.get("weight_kg")
            drive = (c.get("drive") or "").lower()
            v = {"Артикул продавца": c["article"], "Наименование": c.get("title_wb") or c["title"], "Категория продавца": "Автомобили новые",
                 "Бренд": c["brand"], "Описание": c.get("annotation"), "Фото": ";".join(ph), "Количество мест (шт.)": 1,
                 "Вес (кг)": W, "Вес с упаковкой (кг)": W, "Высота упаковки": D and round(D[2] / 10), "Длина упаковки": D and round(D[0] / 10),
                 "Ширина упаковки": D and round(D[1] / 10), "Год выпуска": c["year"], "Модельный год": c["year"], "КПП": (kpp_ozon(c.get("kpp")) or "").lower(),
                 "Комплектация": c["trim"], "Кузов": (c.get("body") or "").lower(), "Модель автомобиля": c["model"],
                 "Мощность двигателя (л.с.)": c.get("hp"), "Название цвета": c["color"], "Цвет автомобиля": c.get("color_base") or base_color(c["color"]),
                 "Объем двигателя (л)": c.get("volume_l"), "Привод": "полный" if "полн" in drive else "задний" if "задн" in drive else "передний",
                 "Рулевое управление": "левое", "Тип двигателя": {"бензин": "бензиновый", "дизель": "дизельный"}.get((c.get("engine") or "").lower(), (c.get("engine") or "").lower())}
            for k, x in v.items():
                if k in H and x not in (None, ""):
                    ws.cell(r, H[k]).value = x
            r += 1
        wb.save(f)
        out.append(f)

    report["no_tnved"], report["no_weight"] = sorted(report["no_tnved"]), sorted(report["no_weight"])
    report["files"] = [p.name for p in out]
    print(json.dumps(report, ensure_ascii=False, indent=0))
    worst = 0
    for f in out:
        rc = subprocess.run([sys.executable, str(INT / "excel_check.py"), str(f), "--quiet"], cwd=ROOT).returncode
        worst = max(worst, rc)
    sys.exit(worst)


if __name__ == "__main__":
    main()
