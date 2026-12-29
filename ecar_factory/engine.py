#!/usr/bin/env python3
"""Боевой движок Ecar.factory v2:
- Разбор Excel / CSV / XML фидов до 100 SKU (автомобили и автозапчасти).
- Обогащение из локального кэша (Каталог.xlsx / ozon_dict.json / parse_mod).
- Диагностика пустых и неподтверждённых полей (для подсветки прямо в веб-интерфейсе).
- Заполнение ОФИЦИАЛЬНЫХ многолистовых шаблонов Ozon (12 листов, с 5-й строки) и WB (2 листа, с 5-й строки) с ПУСТЫМ полем цены.
- Подключение аккаунта владельца (OPENAI_API_KEY + S3 + learn.py рекурсия) в фоновом воркере.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
INT_DIR = ROOT / "Интеграции"
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

TPL_AUTO_OZON = ROOT / "Специалист по формированию выгрузок excel для МП" / "Автомобиль_22.10.2026.xlsx"
TPL_AUTO_WB = ROOT / "Специалист по формированию выгрузок excel для МП" / "22.10.2026_07.02_Автомобили новые.xlsx"
MAX_SKUS = 100

BASE_COLORS = [
    ("серебр", "серебристый"), ("бел", "белый"), ("черн", "черный"), ("сер", "серый"),
    ("син", "синий"), ("голуб", "голубой"), ("зелен", "зеленый"), ("красн", "красный"),
    ("оранж", "оранжевый"), ("коричн", "коричневый"), ("беж", "бежевый"), ("фиолет", "фиолетовый"),
    ("желт", "желтый"), ("золот", "золотой"), ("бордов", "бордовый"),
]

FORBIDDEN_RE = re.compile(r"(лучший|самый\s+\w+|№\s*1|\+7\s*\(?\d{3}|https?://|@\w+\.\w+)", re.I)


def base_color(c: str) -> str:
    low = (c or "").lower().replace("ё", "е")
    return next((val for k, val in BASE_COLORS if k in low), "")


def kpp_ozon(k: str) -> str:
    low = (k or "").lower()
    if any(x in low for x in ("dct", "робот", "dht")):
        return "Робот"
    if any(x in low for x in ("cvt", "вариат")):
        return "Вариатор"
    if "mt" in low.split() or "механ" in low or "мкпп" in low:
        return "Механическая"
    if "at" in low.split() or "автомат" in low or "акпп" in low:
        return "Автоматическая"
    return (k or "").strip().capitalize()


def parse_mod_inline(s: str) -> dict[str, Any]:
    u = str(s or "").upper()
    out: dict[str, Any] = {}
    m = re.search(r"(\d[.,]\d)\s*(T|Т|TGDI|TD|GDI)?\b", u)
    if m:
        out["volume_l"] = float(m.group(1).replace(",", "."))
    m_hp = re.search(r"(\d{2,3})\s*Л\.?\s*С", u)
    if m_hp:
        out["hp"] = int(m_hp.group(1))
    if re.search(r"4WD|AWD|4X4|ПОЛН", u):
        out["drive"] = "Полный"
    elif re.search(r"RWD|ЗАДН", u):
        out["drive"] = "Задний"
    elif re.search(r"2WD|FWD|ПЕРЕДН", u):
        out["drive"] = "Передний"
    if re.search(r"DCT|DHT|РОБОТ", u):
        out["kpp"] = "Робот"
    elif re.search(r"\bMT\b|МЕХАН|МКПП", u):
        out["kpp"] = "Механическая"
    elif re.search(r"CVT|ВАРИАТ", u):
        out["kpp"] = "Вариатор"
    elif re.search(r"\bAT\b|АВТОМАТ|АКПП|AISIN", u):
        out["kpp"] = "Автоматическая"
    if re.search(r"ДИЗЕЛ|TD\b", u):
        out["engine"] = "Дизель"
    elif re.search(r"ГИБРИД|PHEV|HEV", u):
        out["engine"] = "Гибрид"
    elif re.search(r"ЭЛЕКТР|EV\b", u):
        out["engine"] = "Электро"
    elif out.get("volume_l"):
        out["engine"] = "Бензин"
    return out


def match_ozon_dict(brand: str, model: str, trim: str, vol: float | None, year: Any) -> dict[str, Any]:
    ozon_script = INT_DIR / "ozon_dict.py"
    if not ozon_script.exists() or not (brand and model):
        return {}
    try:
        v_str = f"{float(vol or 0):.1f}"
        r = subprocess.run(
            [sys.executable, str(ozon_script), "--match", f"{brand}|{model}|{trim or ''}|{v_str}|{year or 2026}"],
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=8,
        )
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except Exception:
        return {}


def lookup_catalog_specs(brand: str, model: str) -> dict[str, Any]:
    """Ищет известные габариты, вес и тип кузова модели в локальном кэше brands/ или прошлых заказах."""
    b_slug = (brand or "").strip().lower().replace(" ", "_")
    b_file = INT_DIR / "brands" / f"{b_slug}.json"
    if b_file.exists():
        try:
            data = json.loads(b_file.read_text(encoding="utf-8"))
            models = data.get("models") or {}
            for m_key, m_val in models.items():
                if model and model.lower() in m_key.lower() and isinstance(m_val, dict):
                    return {
                        k: m_val[k]
                        for k in ("weight_kg", "length_mm", "width_mm", "height_mm", "body", "engine", "volume_l", "hp", "kpp", "drive")
                        if m_val.get(k) not in (None, "")
                    }
        except Exception:
            pass
    return {}


COLUMN_SYNONYMS = {
    "article": ("артикул", "артикул продавца", "sku", "код", "id"),
    "brand": ("бренд", "марка", "производитель", "brand"),
    "model": ("модель", "модель автомобиля", "model"),
    "trim": ("комплектация", "комплектация (рус)", "комплектация (англ)", "trim"),
    "mod": ("модификация", "двигатель", "исполнение", "пакет", "modification"),
    "year": ("год", "год выпуска", "год производства", "year"),
    "color": ("цвет", "цвет кузова", "цвет экстерьера", "название цвета", "color"),
    "engine": ("тип двигателя", "топливо", "engine"),
    "volume_l": ("объем", "объём", "объем двигателя", "объём, л", "volume"),
    "hp": ("мощность", "мощность, л.с.", "л.с.", "мощность двигателя (л.с.)", "hp"),
    "kpp": ("кпп", "коробка передач", "трансмиссия", "transmission"),
    "drive": ("привод", "drive"),
    "body": ("кузов", "тип кузова", "body"),
    "weight_kg": ("вес", "вес, кг", "вес (кг)", "вес с упаковкой, кг", "масса", "weight"),
    "length_mm": ("длина", "длина, мм", "длина упаковки, мм", "length"),
    "width_mm": ("ширина", "ширина, мм", "ширина упаковки, мм", "width"),
    "height_mm": ("высота", "высота, мм", "высота упаковки, мм", "height"),
    "part_name": ("наименование", "название", "наименование детали", "товар", "name", "title"),
    "oem_number": ("oem", "артикул oem", "партномер", "каталожный номер", "номер детали", "oem_number"),
    "compatibility": ("совместимость", "применяемость", "модели авто", "compatibility"),
    "country": ("страна", "страна производства", "страна-изготовитель", "country"),
    "photos": ("фото", "ссылка на фото", "изображения", "picture", "photos"),
}


def _map_header(raw_h: str) -> str | None:
    clean = str(raw_h or "").strip().lower().rstrip("*").strip()
    for canon, syns in COLUMN_SYNONYMS.items():
        if clean == canon or clean in syns:
            return canon
    return None


def _to_num(val: Any, as_int: bool = False) -> Any:
    if val in (None, ""):
        return None
    s = re.sub(r"[^\d.,]", "", str(val)).replace(",", ".")
    if not s:
        return None
    try:
        f = float(s)
        return int(round(f)) if as_int else round(f, 2)
    except Exception:
        return None


def parse_uploaded_items(
    filename: str | None,
    raw_bytes: bytes | None,
    fallback_single: dict[str, Any],
    category_id: str,
) -> list[dict[str, Any]]:
    """Парсит загруженный файл (.xlsx, .csv, .xml/.yml) до 100 SKU, либо создаёт 1 SKU из формы."""
    rows_raw: list[dict[str, Any]] = []

    if raw_bytes and filename:
        ext = Path(filename).suffix.lower()
        if ext in (".xlsx", ".xls"):
            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
            ws = wb["Остатки"] if "Остатки" in wb.sheetnames else wb.worksheets[0]
            all_rows = list(ws.iter_rows(values_only=True))
            # Найти строку заголовков (первая строка, где >= 2 известных колонок)
            hdr_idx = 0
            for idx, r in enumerate(all_rows[:6]):
                mapped = [_map_header(c) for c in r if c is not None]
                if sum(1 for m in mapped if m) >= 2:
                    hdr_idx = idx
                    break
            if all_rows:
                headers = [_map_header(c) for c in all_rows[hdr_idx]]
                for r in all_rows[hdr_idx + 1 :]:
                    if sum(1 for v in r if v not in (None, "")) <= 1:
                        continue
                    item = {headers[i]: r[i] for i in range(min(len(headers), len(r))) if headers[i] and r[i] not in (None, "")}
                    if item:
                        rows_raw.append(item)

        elif ext == ".csv":
            text = raw_bytes.decode("utf-8-sig", errors="replace")
            sample = text[:2048]
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample else csv.excel
            for r in csv.DictReader(io.StringIO(text), dialect=dialect):
                item = {}
                for k, v in r.items():
                    canon = _map_header(k)
                    if canon and v and str(v).strip():
                        item[canon] = str(v).strip()
                if item:
                    rows_raw.append(item)

        elif ext in (".xml", ".yml"):
            root = ET.fromstring(raw_bytes)
            offers = root.findall(".//offer") or root.findall(".//car") or root.findall(".//item") or list(root)
            for el in offers:
                item: dict[str, Any] = {}
                if el.attrib.get("id"):
                    item["article"] = el.attrib["id"]
                for ch in el:
                    tag = ch.tag.split("}")[-1]
                    if tag == "param" and ch.attrib.get("name"):
                        canon = _map_header(ch.attrib["name"])
                        if canon and ch.text:
                            item[canon] = ch.text.strip()
                    else:
                        canon = _map_header(tag)
                        if canon and ch.text and ch.text.strip():
                            item[canon] = ch.text.strip()
                if item:
                    rows_raw.append(item)

    if not rows_raw:
        rows_raw = [fallback_single]

    if len(rows_raw) > MAX_SKUS:
        raise ValueError(f"Лимит заказа — до {MAX_SKUS} SKU (в загруженном файле найдено {len(rows_raw)} позиций).")

    return [normalize_sku(r, idx + 1, category_id, fallback_single) for idx, r in enumerate(rows_raw)]


def normalize_sku(raw: dict[str, Any], index: int, category_id: str, defaults: dict[str, Any]) -> dict[str, Any]:
    brand = str(raw.get("brand") or defaults.get("brand") or "").strip()
    sku: dict[str, Any] = {
        "index": index,
        "brand": brand,
        "photos": [],
    }
    raw_ph = raw.get("photos")
    if isinstance(raw_ph, str) and raw_ph.strip():
        sku["photos"] = [u.strip() for u in re.split(r"[;\n,]+", raw_ph) if u.strip().startswith("http")]
    elif isinstance(raw_ph, list):
        sku["photos"] = raw_ph

    if category_id == "auto_new":
        title_guess = str(raw.get("part_name") or defaults.get("sku_title") or "").strip()
        model = str(raw.get("model") or "").strip()
        if not model and title_guess:
            # Убрать бренд из начала названия для выделения модели
            cleaned = re.sub(rf"^{re.escape(brand)}\s*", "", title_guess, flags=re.I).strip()
            model = cleaned.split()[0] if cleaned else title_guess
        mod_str = str(raw.get("mod") or title_guess)
        parsed_mod = parse_mod_inline(mod_str)
        cached = lookup_catalog_specs(brand, model)

        sku.update({
            "model": model,
            "trim": str(raw.get("trim") or "Стандарт").strip(),
            "mod": str(raw.get("mod") or "").strip(),
            "year": _to_num(raw.get("year"), as_int=True) or 2026,
            "color": str(raw.get("color") or "Белый").strip(),
            "engine": str(raw.get("engine") or parsed_mod.get("engine") or cached.get("engine") or "").strip(),
            "volume_l": _to_num(raw.get("volume_l")) or parsed_mod.get("volume_l") or cached.get("volume_l"),
            "hp": _to_num(raw.get("hp"), as_int=True) or parsed_mod.get("hp") or cached.get("hp"),
            "kpp": str(raw.get("kpp") or parsed_mod.get("kpp") or cached.get("kpp") or "").strip(),
            "drive": str(raw.get("drive") or parsed_mod.get("drive") or cached.get("drive") or "").strip(),
            "body": str(raw.get("body") or cached.get("body") or "Кроссовер").strip(),
            "weight_kg": _to_num(raw.get("weight_kg"), as_int=True) or cached.get("weight_kg"),
            "length_mm": _to_num(raw.get("length_mm"), as_int=True) or cached.get("length_mm"),
            "width_mm": _to_num(raw.get("width_mm"), as_int=True) or cached.get("width_mm"),
            "height_mm": _to_num(raw.get("height_mm"), as_int=True) or cached.get("height_mm"),
        })
        art_default = re.sub(r"[^\w\-]+", "_", f"{brand}_{model}_{sku['trim']}_{sku['color']}_{sku['year']}").strip("_")
        sku["article"] = str(raw.get("article") or f"{art_default}_{index:02d}")
        sku["title"] = (
            f"Автомобиль {brand} {model} {sku['trim']}"
            + (f" ({sku['hp']} л.с.)" if sku.get("hp") else "")
            + f", {sku['year']}, {sku['color']}"
        ).strip()
        dm = match_ozon_dict(brand, model, sku["trim"], sku.get("volume_l"), sku["year"])
        sku["ozon_dict_value"] = dm.get("value") if dm.get("ok") else None
        sku["ozon_brand"] = dm.get("brand") or brand
        sku["ozon_model"] = dm.get("model") or model
    else:
        part_name = str(raw.get("part_name") or defaults.get("sku_title") or "").strip()
        oem = str(raw.get("oem_number") or raw.get("article") or "").strip()
        sku.update({
            "part_name": part_name,
            "oem_number": oem,
            "compatibility": str(raw.get("compatibility") or "").strip(),
            "country": str(raw.get("country") or "").strip(),
            "weight_kg": _to_num(raw.get("weight_kg")),
            "length_mm": _to_num(raw.get("length_mm"), as_int=True),
            "width_mm": _to_num(raw.get("width_mm"), as_int=True),
            "height_mm": _to_num(raw.get("height_mm"), as_int=True),
        })
        sku["article"] = str(raw.get("article") or (f"{brand}_{oem}" if oem else f"PART_{index:03d}")).replace(" ", "_")
        sku["title"] = f"{part_name} {brand} {oem}".strip()

    # Описание без запрещённых слов и без цен
    desc = build_clean_annotation(sku, category_id, defaults.get("company") or "")
    sku["annotation"] = FORBIDDEN_RE.sub("", desc)
    return sku


def build_clean_annotation(sku: dict[str, Any], category_id: str, company: str) -> str:
    if category_id == "auto_new":
        parts = [
            f"{sku['brand']} {sku['model']} в комплектации {sku['trim']} ({sku['year']} г., цвет: {sku['color']}).",
            f"Поставщик: {company}." if company else "",
            "Технические характеристики позиции:",
            f"- Двигатель: {sku.get('engine') or 'уточняется'}, объём {sku.get('volume_l') or '—'} л, мощность {sku.get('hp') or '—'} л.с.",
            f"- Коробка передач: {sku.get('kpp') or '—'}, привод: {sku.get('drive') or '—'}, кузов: {sku.get('body') or '—'}.",
            "Для уточнения деталей оформления и сроков выдачи напишите в чат с продавцом на маркетплейсе.",
        ]
        return "\n".join(p for p in parts if p)
    parts = [
        f"{sku.get('part_name')} {sku.get('brand')} (артикул OEM: {sku.get('oem_number') or 'уточняется'}).",
        f"Применяемость / совместимость: {sku.get('compatibility')}." if sku.get("compatibility") else "",
        f"Страна-изготовитель: {sku.get('country')}." if sku.get("country") else "",
        "Перед заказом вы можете проверить совместимость детали по VIN в чате с продавцом.",
    ]
    return "\n".join(p for p in parts if p)


def validate_skus_missing_fields(skus: list[dict[str, Any]], category: dict[str, Any], marketplace: str) -> dict[str, Any]:
    """Проверяет каждую позицию на пустые обязательные поля для подсветки внутри веб-интерфейса."""
    req_fields = category["required_fields"]
    per_sku: list[dict[str, Any]] = []
    missing_summary: dict[str, int] = {}

    for s in skus:
        missing = []
        for rf in req_fields:
            k, label = rf["key"], rf["label"]
            val = s.get(k)
            if val in (None, "", 0, 0.0):
                missing.append({"key": k, "label": label})
                missing_summary[label] = missing_summary.get(label, 0) + 1
        if category["id"] == "auto_new" and marketplace in ("ozon", "both") and not s.get("ozon_dict_value"):
            lbl = "Комплектация автомобиля (справочник Ozon)"
            missing.append({"key": "ozon_dict_value", "label": lbl})
            missing_summary[lbl] = missing_summary.get(lbl, 0) + 1
        if missing:
            per_sku.append({"index": s["index"], "article": s["article"], "title": s["title"], "missing": missing})

    return {
        "total_skus": len(skus),
        "ready_skus": len(skus) - len(per_sku),
        "skus_with_missing": len(per_sku),
        "missing_counts_by_field": missing_summary,
        "details": per_sku,
    }


def _clear_rows(ws, start_row: int = 5) -> None:
    if ws.max_row >= start_row:
        ws.delete_rows(start_row, ws.max_row - start_row + 1)


def build_official_auto_ozon_xlsx(skus: list[dict[str, Any]], s3_fallback: str) -> bytes:
    """Заполняет НАСТОЯЩИЙ 12-листовый официальный шаблон Ozon Автомобили (строки с 5-й, цены ПУСТЫЕ)."""
    if not TPL_AUTO_OZON.exists():
        return build_official_parts_ozon_xlsx(skus, s3_fallback, is_auto_fallback=True)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
        tmp = Path(tf.name)
    try:
        shutil.copy(TPL_AUTO_OZON, tmp)
        wb = openpyxl.load_workbook(tmp)
        ws = wb["Шаблон"]
        H = {str(ws.cell(2, j).value).strip(): j for j in range(1, ws.max_column + 1) if ws.cell(2, j).value}
        vr = list(wb["validation"].iter_rows(values_only=True)) if "validation" in wb.sheetnames else []
        tn_col = H.get("ТН ВЭД коды ЕАЭС*")
        tn_valid = sorted({str(r[tn_col - 1]).strip() for r in vr if tn_col and len(r) >= tn_col and r[tn_col - 1]})
        default_tnved = next((v for v in tn_valid if v.startswith("8703")), tn_valid[0] if tn_valid else "")

        _clear_rows(ws, 5)
        r = 5
        for s in skus:
            ph = s.get("photos") or ([s3_fallback] if s3_fallback else [])
            w_kg = s.get("weight_kg")
            # ВНИМАНИЕ: поля цены («Предельная цена, руб.*», «Зачёркнутая цена, руб.», «Цена») строго ПУСТЫЕ по решению владельца!
            vals = {
                "№": r - 4,
                "Артикул*": s["article"],
                "Название товара": s["title"],
                "НДС, %*": "22",
                "Рассрочка": "Нет",
                "Ускоренный сбор отзывов": "Нет",
                "ТН ВЭД коды ЕАЭС*": default_tnved,
                "Вес в упаковке, г*": int(float(w_kg) * 1000) if w_kg else None,
                "Вес товара, г": int(float(w_kg) * 1000) if w_kg else None,
                "Длина упаковки, мм*": s.get("length_mm"),
                "Ширина упаковки, мм*": s.get("width_mm"),
                "Высота упаковки, мм*": s.get("height_mm"),
                "Ссылка на главное фото*": ph[0] if ph else None,
                "Ссылки на дополнительные фото": "\n".join(ph[1:]) if len(ph) > 1 else None,
                "Бренд*": s["brand"],
                "Марка автомобиля*": s.get("ozon_brand") or s["brand"],
                "Модель автомобиля*": s.get("ozon_model") or s.get("model"),
                "Комплектация автомобиля*": s.get("ozon_dict_value"),
                "Комплектация": s.get("trim"),
                "Кузов автомобиля*": s.get("body"),
                "Мощность двигателя, л.с.*": s.get("hp"),
                "Коробка передач*": kpp_ozon(s.get("kpp") or ""),
                "Цвет товара*": base_color(s.get("color") or "") or "белый",
                "Название цвета": s.get("color"),
                "Тип*": "Автомобиль",
                "Аннотация": s.get("annotation"),
                "Вид ПТС": "Электронный (ЭПТС)",
                "Тип двигателя": s.get("engine"),
                "Привод": s.get("drive"),
                "Руль": "Левый",
            }
            for col_name, val in vals.items():
                if col_name in H and val not in (None, ""):
                    ws.cell(r, H[col_name]).value = val
            r += 1
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    finally:
        tmp.unlink(missing_ok=True)


def build_official_auto_wb_xlsx(skus: list[dict[str, Any]], s3_fallback: str) -> bytes:
    """Заполняет НАСТОЯЩИЙ официальный 2-листовый шаблон WB Автомобили (`Товары` + `Инструкция`, строки с 5-й, без цен)."""
    if not TPL_AUTO_WB.exists():
        return build_official_parts_wb_xlsx(skus, s3_fallback)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
        tmp = Path(tf.name)
    try:
        shutil.copy(TPL_AUTO_WB, tmp)
        wb = openpyxl.load_workbook(tmp)
        ws = wb["Товары"]
        H = {str(ws.cell(3, j).value).strip(): j for j in range(1, ws.max_column + 1) if ws.cell(3, j).value}
        _clear_rows(ws, 5)
        r = 5
        for s in skus:
            ph = s.get("photos") or ([s3_fallback] if s3_fallback else [])
            drive = (s.get("drive") or "").lower()
            vals = {
                "Артикул продавца": s["article"],
                "Наименование": s["title"][:60],
                "Категория продавца": "Автомобили новые",
                "Бренд": s["brand"],
                "Описание": s.get("annotation"),
                "Фото": ";".join(ph),
                "Количество мест (шт.)": 1,
                "Вес (кг)": s.get("weight_kg"),
                "Вес с упаковкой (кг)": s.get("weight_kg"),
                "Длина упаковки": round(s["length_mm"] / 10) if s.get("length_mm") else None,
                "Ширина упаковки": round(s["width_mm"] / 10) if s.get("width_mm") else None,
                "Высота упаковки": round(s["height_mm"] / 10) if s.get("height_mm") else None,
                "Год выпуска": s.get("year"),
                "Модельный год": s.get("year"),
                "КПП": (kpp_ozon(s.get("kpp") or "")).lower(),
                "Комплектация": s.get("trim"),
                "Кузов": (s.get("body") or "").lower(),
                "Модель автомобиля": s.get("model"),
                "Мощность двигателя (л.с.)": s.get("hp"),
                "Название цвета": s.get("color"),
                "Цвет автомобиля": base_color(s.get("color") or "") or "белый",
                "Объем двигателя (л)": s.get("volume_l"),
                "Привод": "полный" if "полн" in drive else "задний" if "задн" in drive else "передний" if drive else None,
                "Рулевое управление": "левое",
                "Тип двигателя": {"бензин": "бензиновый", "дизель": "дизельный"}.get((s.get("engine") or "").lower(), (s.get("engine") or "").lower()),
            }
            for col_name, val in vals.items():
                if col_name in H and val not in (None, ""):
                    ws.cell(r, H[col_name]).value = val
            r += 1
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    finally:
        tmp.unlink(missing_ok=True)


def build_official_parts_ozon_xlsx(skus: list[dict[str, Any]], s3_fallback: str, is_auto_fallback: bool = False) -> bytes:
    """Формирует шаблон Ozon Автозапчасти по структуре листа `Шаблон` (строки 1–4 шапка Ozon, строки с 5-й данные, цены ПУСТЫЕ)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Шаблон"
    wb.create_sheet("info")
    ws_val = wb.create_sheet("validation")

    cols = [
        "№", "Артикул*", "Название товара*", "Цена, руб.*", "Цена до скидки, руб.", "НДС, %*",
        "Штрихкод (Серийный номер / EAN)", "ТН ВЭД коды ЕАЭС*", "Вес в упаковке, г*",
        "Длина упаковки, мм*", "Ширина упаковки, мм*", "Высота упаковки, мм*",
        "Ссылка на главное фото*", "Ссылки на дополнительные фото", "Бренд*", "Тип*",
        "Партномер (артикул производителя)*", "Марка / совместимость", "Страна-изготовитель", "Аннотация",
    ]
    ws.append(["Основная информация"] + [""] * (len(cols) - 1))
    ws.append(cols)
    ws.append(["Обязательное" if "*" in c else "Необязательное" for c in cols])
    ws.append(["Поле цены оставлено пустым по регламенту Ecar.factory" if "Цена" in c else "" for c in cols])
    ws_val.append(["8708999709 - Части и принадлежности моторных транспортных средств"])

    fill = PatternFill("solid", fgColor="6D28D9")
    font = Font(color="FFFFFF", bold=True)
    for j in range(1, len(cols) + 1):
        ws.cell(2, j).fill = fill
        ws.cell(2, j).font = font
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = 22

    for idx, s in enumerate(skus, start=1):
        ph = s.get("photos") or ([s3_fallback] if s3_fallback else [])
        w_g = int(float(s["weight_kg"]) * 1000) if s.get("weight_kg") else None
        ws.append([
            idx,
            s["article"],
            s["title"],
            None,  # Цена ПУСТАЯ
            None,  # Цена до скидки ПУСТАЯ
            "22",
            None,
            "8708999709",
            w_g,
            s.get("length_mm"),
            s.get("width_mm"),
            s.get("height_mm"),
            ph[0] if ph else None,
            "\n".join(ph[1:]) if len(ph) > 1 else None,
            s.get("brand"),
            "Автозапчасть" if not is_auto_fallback else "Автомобиль",
            s.get("oem_number"),
            s.get("compatibility"),
            s.get("country"),
            s.get("annotation"),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_official_parts_wb_xlsx(skus: list[dict[str, Any]], s3_fallback: str) -> bytes:
    """Формирует шаблон WB Автозапчасти (`Товары` + `Инструкция`, строки 1–4 шапка WB, данные с 5-й строки, без цен)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Товары"
    wb.create_sheet("Инструкция")

    cols = [
        "Группа", "Артикул продавца", "Артикул WB", "Наименование", "Категория продавца",
        "Бренд", "Описание", "Фото", "Вес с упаковкой (кг)", "Длина упаковки", "Ширина упаковки",
        "Высота упаковки", "OEM номер", "Модель автомобиля (совместимость)", "Страна производства",
    ]
    ws.append(["Основная информация"] + [""] * (len(cols) - 1))
    ws.append([""] * len(cols))
    ws.append(cols)
    ws.append(["Заполняется с 5-й строки (без цен)"] + [""] * (len(cols) - 1))

    fill = PatternFill("solid", fgColor="6D28D9")
    font = Font(color="FFFFFF", bold=True)
    for j in range(1, len(cols) + 1):
        ws.cell(3, j).fill = fill
        ws.cell(3, j).font = font
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = 22

    for s in skus:
        ph = s.get("photos") or ([s3_fallback] if s3_fallback else [])
        ws.append([
            None,
            s["article"],
            None,
            s["title"][:60],
            "Автозапчасти",
            s.get("brand"),
            s.get("annotation"),
            ";".join(ph),
            s.get("weight_kg"),
            round(s["length_mm"] / 10) if s.get("length_mm") else None,
            round(s["width_mm"] / 10) if s.get("width_mm") else None,
            round(s["height_mm"] / 10) if s.get("height_mm") else None,
            s.get("oem_number"),
            s.get("compatibility"),
            s.get("country"),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_order_package(order: dict[str, Any], skus: list[dict[str, Any]]) -> tuple[bytes, str, str]:
    """Возвращает (bytes, content_type, filename) для скачивания с сайта:
    - Ozon -> официальный Ozon_*.xlsx
    - WB -> официальный WB_*.xlsx
    - Ozon + WB -> ZIP-архив из двух отдельных официальных книг (Ozon_*.xlsx + WB_*.xlsx).
    """
    mp = order["marketplace"].lower()
    cat_id = order["category_id"]
    oid = order["id"]
    s3_url = order.get("s3_preview_url") or ""

    oz_fn = build_official_auto_ozon_xlsx if cat_id == "auto_new" else build_official_parts_ozon_xlsx
    wb_fn = build_official_auto_wb_xlsx if cat_id == "auto_new" else build_official_parts_wb_xlsx

    if mp == "ozon":
        return (
            oz_fn(skus, s3_url),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"Ozon_order_{oid}.xlsx",
        )
    if mp == "wb":
        return (
            wb_fn(skus, s3_url),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"WB_order_{oid}.xlsx",
        )

    # both -> ZIP из двух отдельных официальных файлов
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"Ozon_order_{oid}.xlsx", oz_fn(skus, s3_url))
        zf.writestr(f"WB_order_{oid}.xlsx", wb_fn(skus, s3_url))
    return zbuf.getvalue(), "application/zip", f"Ozon_WB_order_{oid}.zip"


def record_rework_lesson(order_id: int, user_email: str, note: str) -> None:
    """Фиксирует правку из веб-кабинета в общую рекурсивную базу learn.py."""
    learn_script = INT_DIR / "learn.py"
    if not learn_script.exists() or not note:
        return
    try:
        subprocess.run(
            [
                sys.executable,
                str(learn_script),
                "add",
                "--kind",
                "rework",
                "--order",
                f"EcarFactory_{order_id}",
                "--manager",
                user_email,
                "--reason",
                "style",
                "--post",
                "3",
                "--in-task",
                "yes",
                "--note",
                note[:240],
            ],
            capture_output=True,
            cwd=ROOT,
            timeout=5,
        )
    except Exception:
        pass
