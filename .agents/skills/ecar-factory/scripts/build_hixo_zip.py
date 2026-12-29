#!/usr/bin/env python3
"""Собирает и проверяет чистый статический архив ecar_factory_hixo_static.zip для публикации на HIXO без предупреждений."""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
HIXO = ROOT / "ecar_factory" / "hixo"
OUT_ZIP = ROOT / "ecar_factory_hixo_static.zip"

import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ecar_factory.engine import (
    TPL_AUTO_OZON,
    TPL_AUTO_WB,
    build_official_parts_ozon_xlsx,
    build_official_parts_wb_xlsx,
)


def strip_rows_from_5(xlsx_path: Path) -> None:
    items = {}
    with zipfile.ZipFile(xlsx_path, "r") as zin:
        for info in zin.infolist():
            items[info.filename] = zin.read(info.filename)
    xml = items["xl/worksheets/sheet1.xml"].decode("utf-8")
    xml = re.sub(
        r'<row\b[^>]*\br="(\d+)"[^>]*(?:/>|>[\s\S]*?</row>)',
        lambda m: m.group(0) if int(m.group(1)) <= 4 else "",
        xml,
    )
    items["xl/worksheets/sheet1.xml"] = xml.encode("utf-8")
    with zipfile.ZipFile(xlsx_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for k, v in items.items():
            zout.writestr(k, v)


def build() -> Path:
    tpl_dir = HIXO / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)

    if TPL_AUTO_OZON.exists():
        shutil.copy(TPL_AUTO_OZON, tpl_dir / "ozon_auto.xlsx")
        wb = openpyxl.load_workbook(tpl_dir / "ozon_auto.xlsx")
        ws = wb["Шаблон"]
        if ws.max_row >= 5:
            ws.delete_rows(5, ws.max_row - 4)
        wb.save(tpl_dir / "ozon_auto.xlsx")
        strip_rows_from_5(tpl_dir / "ozon_auto.xlsx")

    if TPL_AUTO_WB.exists():
        shutil.copy(TPL_AUTO_WB, tpl_dir / "wb_auto.xlsx")
        wb = openpyxl.load_workbook(tpl_dir / "wb_auto.xlsx")
        ws = wb["Товары"]
        if ws.max_row >= 5:
            ws.delete_rows(5, ws.max_row - 4)
        wb.save(tpl_dir / "wb_auto.xlsx")
        strip_rows_from_5(tpl_dir / "wb_auto.xlsx")

    (tpl_dir / "ozon_parts.xlsx").write_bytes(build_official_parts_ozon_xlsx([], ""))
    (tpl_dir / "wb_parts.xlsx").write_bytes(build_official_parts_wb_xlsx([], ""))

    html = (HIXO / "index.html").read_text(encoding="utf-8").lower()
    if "<form" in html or 'type="file"' in html:
        raise RuntimeError("В index.html обнаружены теги <form> или type=file (вызовут предупреждение HIXO)!")

    files = [
        "index.html",
        "app.js",
        "data/catalog.json",
        "templates/ozon_auto.xlsx",
        "templates/wb_auto.xlsx",
        "templates/ozon_parts.xlsx",
        "templates/wb_parts.xlsx",
    ]
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            fp = HIXO / rel
            if not fp.exists():
                raise FileNotFoundError(f"Отсутствует файл сборки HIXO: {fp}")
            zf.write(fp, arcname=rel)

    print(f"HIXO_RELEASE_OK: {OUT_ZIP} ({round(OUT_ZIP.stat().st_size / 1024, 1)} KB)")
    return OUT_ZIP


if __name__ == "__main__":
    build()
