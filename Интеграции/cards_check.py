#!/usr/bin/env python3
"""Построчная сверка карточек (слайдов) с Excel дилера — CPO 13.11, жалобы менеджеров на цвета.

  python3 Интеграции/cards_check.py "<папка заказа>" [--excel "<Excel дилера>"] [--theme Светлый|Тёмный]

Excel дилера — главный источник ассортимента: одна строка = одна карточка. Ищется в «00 От дилера» (*.xlsx Ozon/WB).
Папка карточки = «02 Слайды/<тема>/<бренд модель>/<комплектация …>/<цвет> <артикул>».

Блокирует (exit 1):
  C1 строка Excel без карточки            C2 карточка с артикулом, которого нет в Excel
  C3 цвет карточки ≠ «Название цвета» в Excel (в т.ч. «Серый» вместо «Мокрый асфальт»)
  C4 модель карточки ≠ модель строки        C5 комплектация из названия товара не найдена в пути карточки
  C6 в карточке нет обложки 01
Отчёт: «03 Контроль/Сверка карточек с Excel.md».
"""
import argparse, re, sys, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from excel_check import Sheet, norm  # noqa: E402


def stem_words(s):
    return {w[:5] for w in norm(s).split() if len(w) >= 3}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order")
    ap.add_argument("--excel")
    ap.add_argument("--theme")
    a = ap.parse_args()
    od = Path(a.order)
    src = Path(a.excel) if a.excel else None
    if not src:
        cands = [p for p in sorted((od / "00 От дилера").glob("*.xls*")) if not p.name.startswith("~")]
        for p in cands:
            try:
                Sheet(p)
                src = p
                break
            except SystemExit:
                continue
    if not src:
        print("Excel дилера не найден — сверка невозможна (C0). Спросить у инициатора или указать --excel.")
        sys.exit(2)
    sh = Sheet(src)
    jt = sh.find("Название товара") or sh.find("Наименование")
    jc, jm = sh.find("Название цвета"), sh.find("Модель автомобиля")
    jb = sh.find("Марка автомобиля") or sh.find("Бренд")

    slides = od / "02 Слайды"
    themes = [slides / a.theme] if a.theme else [p for p in slides.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))] if slides.is_dir() else []
    cards = {}  # (theme, article) -> path
    for th in themes:
        for d in th.rglob("*"):
            if d.is_dir() and any(d.glob("*.jpg")):
                art = d.name.split(" ")[-1]
                cards[(th.name, art)] = d

    errs, ok = [], 0
    rows = {}
    for i in sh.rows:
        art = str(sh.get(i, sh.aj)).strip()
        rows[art] = i
    for th in themes:
        mine = {art: p for (t, art), p in cards.items() if t == th.name}
        for art, i in rows.items():
            p = mine.get(art)
            if not p:
                errs.append(f"C1 [{th.name}] нет карточки для строки Excel: {art} — {sh.get(i, jt)}")
                continue
            color_card = p.name[: -len(art)].strip()
            color_xl = sh.get(i, jc)
            if color_xl and norm(color_card) != norm(color_xl):
                errs.append(f"C3 [{th.name}] {art}: цвет карточки «{color_card}», в Excel «{color_xl}»")
            rel = p.relative_to(th)
            model_dir = rel.parts[0] if rel.parts else ""
            if jm is not None and sh.get(i, jm) and norm(sh.get(i, jm)) not in norm(model_dir):
                errs.append(f"C4 [{th.name}] {art}: модель карточки «{model_dir}», в Excel «{sh.get(i, jm)}»")
            if jb is not None and sh.get(i, jb) and norm(sh.get(i, jb)) not in norm(model_dir) and len(rel.parts) > 1:
                pass  # бренд в имени папки может отсутствовать — не ошибка
            title = str(sh.get(i, jt) or "")
            trim_dir = rel.parts[1] if len(rel.parts) > 2 else ""
            tw = stem_words(re.sub(r"^\d+\s+", "", trim_dir)) - stem_words("2024 2025 2026 fwd 4wd awd")
            tw = {w for w in tw if not re.fullmatch(r"[\d.,t]+", w)}
            if tw and title and not (tw & stem_words(title)):
                errs.append(f"C5 [{th.name}] {art}: комплектация карточки «{trim_dir}» не совпадает с «{title}»")
            if not any(p.glob("01*")):
                errs.append(f"C6 [{th.name}] {art}: нет обложки 01")
            ok += 1
        for art, p in mine.items():
            if art not in rows:
                errs.append(f"C2 [{th.name}] карточка без строки в Excel: {p.relative_to(slides)}")
    lines = [f"# Сверка карточек с Excel — {od.name}", "",
             f"- Excel дилера: {src.name}, строк {len(rows)}; тем: {len(themes)}; сверено карточек: {ok}",
             f"- ошибок: {len(errs)}", ""]
    if errs:
        lines += ["## Ошибки (пакет не отправлять)", *[f"- {e}" for e in errs[:300]]]
        if len(errs) > 300:
            lines.append(f"- … ещё {len(errs) - 300}")
    text = "\n".join(lines) + "\n"
    if (od / "03 Контроль").is_dir():
        (od / "03 Контроль" / "Сверка карточек с Excel.md").write_text(text, encoding="utf-8")
    print(text if len(text) < 6000 else text[:6000] + "\n…(полный список в 03 Контроль)")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
