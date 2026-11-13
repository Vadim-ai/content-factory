#!/usr/bin/env python3
"""Проверка «никаких диапазонов в карточке» (решение CPO 23.10.2026).
  python3 "Интеграции/lint_specs.py" "<папка заказа>"  — ищет в текстах, описаниях, рич-контенте и исходниках слайдов
  диапазоны ТТХ и «на выбор»: «143–150 л.с.», «2WD / 4WD», «передний или полный», «в зависимости от версии», «от 1.5 до 2.0 л».
Код выхода 1, если найдено. Узлы 3 и 7 бракуют заказ по этим находкам."""
import os, re, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U = r"(?:л\.?\s?с|hp|мм|см|л\b|кВт|км|Н·м|Нм|дюйм|″|\")"
PATTERNS = [
    (r"\d+(?:[.,]\d+)?\s*[–—-]\s*\d+(?:[.,]\d+)?\s*" + U, "диапазон значения"),
    (r"\bот\s+\d+(?:[.,]\d+)?\s*" + U + r"?\s*до\s+\d+", "«от … до …»"),
    (r"\b(?:2WD|FWD|4WD|AWD)\s*/\s*(?:2WD|FWD|4WD|AWD)\b", "привод на выбор"),
    (r"(?:передн\w*|задн\w*|полн\w*)\s+(?:или|/)\s+(?:передн\w*|задн\w*|полн\w*)", "привод на выбор"),
    (r"(?:механик\w*|робот\w*|автомат\w*|вариатор\w*|МКПП|АКПП|DCT|MT|AT|CVT)\s+(?:или|/)\s+(?:механик\w*|робот\w*|автомат\w*|вариатор\w*|МКПП|АКПП|\d?DCT|\d?MT|AT|CVT)", "КПП на выбор"),
    (r"в\s+зависимости\s+от\s+(?:верси|комплектац|модификац|исполнени)\w*", "«в зависимости от версии»"),
    (r"\bна\s+выбор\b", "«на выбор»"),
]
EXT = (".md", ".json", ".html", ".htm", ".txt", ".csv")
SKIP = ("00 От дилера", "00 Фото от дилера", "00 Текущие карточки", "01 Паспорт модели", "07 Цены", "_старая версия")

def lint(folder):
    base = folder if os.path.isabs(folder) else os.path.join(ROOT, "00 Заказы", folder)
    hits = []
    for dp, _, fs in os.walk(base):
        if any(s in os.path.relpath(dp, base) for s in SKIP): continue
        for f in fs:
            if not f.lower().endswith(EXT): continue
            p = os.path.join(dp, f)
            try: txt = open(p, encoding="utf-8").read()
            except Exception: continue
            for rx, why in PATTERNS:
                for m in re.finditer(rx, txt, re.I):
                    if re.match(r"0\s*[–—-]\s*100\s*км", m.group(0)): continue  # «разгон 0–100 км/ч» — не диапазон ТТХ
                    a, b = max(0, m.start() - 40), m.end() + 40
                    hits.append({"файл": os.path.relpath(p, base), "что": why, "фрагмент": txt[a:b].replace("\n", " ")})
    return hits

# --forbidden: формальные запреты CPO 22.10 в клиентских текстах (телефоны, e-mail, цены, QR, «лучший/№1/самый»).
# Только формальная проверка кодом — вместо повторного чтения текстов моделью; факты и качество проверяет узел 7.
FORBIDDEN = [
    (r"(?<!\d)(?:\+7|8)[\s(\-]*\d{3}[\s)\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)", "телефон"),
    (r"[\w.+-]+@[\w-]+\.[\w.]{2,}", "e-mail"),
    (r"\d[\d\s\u00a0]{2,}\s?(?:₽|руб\.|рубл\w*|руб\b)", "цена"),
    (r"\bQR\b|qr-код|кьюар", "QR"),
    (r"\bлучш(?:ий|ая|ее|ие|его|ей)\b|№\s?1\b|номер\s+один|\bсам(?:ый|ая|ое|ые|ого|ой)\b", "превосходная степень"),
]
FSKIP = SKIP + ("03 Контроль", "04 AB-тест", "06 Excel", "_источники", "_скрипты", "_служебное", "_транзит")
RULE_MENTION = re.compile(r"лучший/№\s?1|\bнет\b[^\n]{0,80}(?:QR|телефон|цен)", re.I)  # строки-самопроверки с перечислением запретов

def lint_forbidden(folder):
    base = folder if os.path.isabs(folder) else os.path.join(ROOT, "00 Заказы", folder)
    hits = []
    for dp, _, fs in os.walk(base):
        if any(s in os.path.relpath(dp, base) for s in FSKIP): continue
        for f in fs:
            if not f.lower().endswith(EXT): continue
            p = os.path.join(dp, f)
            try: txt = open(p, encoding="utf-8").read()
            except Exception: continue
            for rx, why in FORBIDDEN:
                for m in re.finditer(rx, txt, re.I):
                    ls, le = txt.rfind("\n", 0, m.start()) + 1, txt.find("\n", m.end())
                    if RULE_MENTION.search(txt[ls:le if le != -1 else len(txt)]): continue
                    a, b = max(0, m.start() - 40), m.end() + 40
                    hits.append({"файл": os.path.relpath(p, base), "что": why, "фрагмент": txt[a:b].replace("\n", " ")})
    return hits

if __name__ == "__main__":
    if "--forbidden" in sys.argv:
        h = lint_forbidden([x for x in sys.argv[1:] if x != "--forbidden"][0])
    else:
        h = lint(sys.argv[1])
    print(json.dumps({"находок": len(h), "примеры": h[:30]}, ensure_ascii=False, indent=1)); sys.exit(1 if h else 0)
