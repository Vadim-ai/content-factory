#!/usr/bin/env python3
"""Проверка (и дозаполнение) Excel-выгрузки Ozon / WB перед выдачей дилеру.

CPO 13.11: «много ошибок в Excel — проверяй вес авто и заполненность полей; цвета путаются».

  python3 Интеграции/excel_check.py "<файл.xlsx>"                  # проверка, exit 1 = есть блокирующие ошибки
  python3 Интеграции/excel_check.py "<файл.xlsx>" --fix            # дозаполнить пустое → «<имя>_заполнено.xlsx» + повторная проверка
  python3 Интеграции/excel_check.py "<файл.xlsx>" --source "<Excel дилера>"   # построчная сверка с Excel из задачи

positions.json берётся из «01 Паспорт модели» заказа (или --positions). Цены не трогаем (решение CPO 23.10) —
пустые цены идут предупреждением, не ошибкой. Отчёт пишется в «03 Контроль/Проверка Excel — <файл>.md».

Что блокирует выдачу (exit 1):
  E1 пустые обязательные поля          E5 значение не из справочника Ozon (лист validation)
  E2 вес пустой / не в тоннах-граммах / расходится с паспортом > 15 %
  E3 габариты вне диапазона легкового авто     E4 пустые опции комплектации Ozon (салон, комфорт, безопасность…)
  E6 цвета: не из справочника, одно фото на разные цвета, цвет в ссылке фото ≠ цвет строки,
     цвета нет у этой комплектации по паспорту
  E7 дубли артикулов                   E8 расхождение с Excel дилера (--source)
"""
import argparse, difflib, json, re, sys, unicodedata
from pathlib import Path

import openpyxl

PRICE_COLS = ("Предельная цена", "Зачёркнутая цена", "Цена", "Старая цена", "Скидка")
SKIP_REQUIRED = ("SKU", "Штрихкод", "Артикул WB", "Артикул OZON", "NTIN", "VIN", "Дополнительный GTIN", "Видео", "Группа")
OZON_OPTIONS = ("Салон", "Материал салона", "Элементы экстерьера", "Диски", "Вид фар", "Комфорт", "Климат-контроль",
                "Обзор", "Безопасность", "Защита от угона", "Мультимедиа", "Прочие опции")
# пустое в этих колонках блокирует выдачу; в остальных опциях — предупреждение (у авто такого оснащения может не быть)
OZON_CORE = ("Салон", "Материал салона", "Диски", "Вид фар", "Комфорт", "Климат-контроль", "Обзор", "Безопасность", "Мультимедиа")
WB_REQUIRED = ("Артикул продавца", "Наименование", "Категория продавца", "Бренд", "Описание", "Фото", "Вес (кг)",
               "Вес с упаковкой (кг)", "Высота упаковки", "Длина упаковки", "Ширина упаковки", "Комплектация", "Кузов",
               "Модель автомобиля", "Мощность двигателя (л.с.)", "Название цвета", "Привод", "КПП", "Год выпуска")
# диапазоны легкового/коммерческого авто
W_KG = (700, 4500)
DIM_MM = {"Длина": (2500, 7500), "Ширина": (1400, 2600), "Высота": (1200, 3200)}

TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
              ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u",
               "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def norm(s):
    s = unicodedata.normalize("NFC", str(s or "")).lower().replace("ё", "е")
    return re.sub(r"[\s\-_/.,+()«»\"'*;:]+", " ", s).strip()


def translit(s):
    return re.sub(r"[^a-z]", "", "".join(TR.get(c, c) for c in norm(s)))


def num(v):
    if v is None:
        return None
    m = re.findall(r"\d+(?:[.,]\d+)?", str(v).replace(" ", "").replace(" ", ""))
    return [float(x.replace(",", ".")) for x in m] or None


# ---------- чтение шаблона ----------
class Sheet:
    def __init__(self, path):
        self.path = Path(path)
        self.wb = openpyxl.load_workbook(path)
        names = self.wb.sheetnames
        if "Шаблон" in names:
            self.mp, self.ws, hr, self.first = "ozon", self.wb["Шаблон"], 2, 5
            try:
                cfg = {r[0].value: r[1].value for r in self.wb["configs"].iter_rows(max_col=2)}
                hr = int(cfg.get("PRODUCTS_TITLE_ROW_INDEX") or 2)
                self.first = int(cfg.get("PRODUCTS_FIRST_DATA_ROW_INDEX") or 5)
            except Exception:
                pass
        elif "Товары" in names:
            self.mp, self.ws, hr, self.first = "wb", self.wb["Товары"], 3, 5
        else:
            raise SystemExit(f"Не похоже на шаблон Ozon/WB: листы {names}")
        self.head = [c.value for c in self.ws[hr]]
        self.flags = [c.value for c in self.ws[hr + 1]] if self.mp == "ozon" else [None] * len(self.head)
        self.col = {}
        for j, h in enumerate(self.head):
            if h:
                self.col.setdefault(str(h).strip(), j)
        akey = "Артикул*" if self.mp == "ozon" else "Артикул продавца"
        self.aj = self.find(akey.rstrip("*"))
        self.rows = [i for i in range(self.first, self.ws.max_row + 1)
                     if self.ws.cell(i, self.aj + 1).value not in (None, "")]
        self.valid = {}
        if self.mp == "ozon" and "validation" in names:
            vr = list(self.wb["validation"].iter_rows(values_only=True))
            for j in range(len(self.head)):
                vals = {str(r[j]).strip() for r in vr if j < len(r) and r[j] not in (None, "")}
                if vals:
                    self.valid[j] = vals

    def find(self, prefix):
        for h, j in self.col.items():
            if h.rstrip("*").strip() == prefix:
                return j
        for h, j in self.col.items():
            if h.startswith(prefix):
                return j
        return None

    def get(self, i, j):
        return None if j is None else self.ws.cell(i, j + 1).value

    def set(self, i, j, v):
        self.ws.cell(i, j + 1).value = v

    def required(self):
        out = []
        for h, j in self.col.items():
            if any(h.startswith(p) for p in PRICE_COLS + SKIP_REQUIRED):
                continue
            if self.mp == "ozon" and (h.endswith("*") or "Обязательное" in str(self.flags[j] or "")):
                out.append((h, j))
            if self.mp == "wb" and h in WB_REQUIRED:
                out.append((h, j))
        return out


# ---------- паспорта позиций ----------
def load_positions(xlsx, explicit=None):
    files = [Path(explicit)] if explicit else []
    if not files:
        for dd in [xlsx.parent, *xlsx.parents][:4]:
            files = sorted(f for f in dd.glob("01 Паспорт*/positions*.json") if not re.search(r"\.(v\d+|bak)", f.name))
            if files:
                break
    d = []
    for p in files:
        if not p.exists():
            continue
        x = json.load(open(p, encoding="utf-8"))
        if isinstance(x, dict):
            x = x.get("positions") or [y for v in x.values() if isinstance(v, list) for y in v]
        d += [y for y in x if isinstance(y, dict)]
    out = []
    for x in d:
        if not isinstance(x, dict):
            continue
        ex = x.get("extra") or {}
        w = x.get("curb_kg") or x.get("mass_kg") or x.get("weight_kg") or ex.get("Снаряжённая масса, кг") or ex.get("Масса, кг")
        out.append({"brand": norm(x.get("brand")), "model": norm(x.get("model")), "trim": norm(x.get("trim")),
                    "year": str(x.get("year") or ""), "eq": [str(e) for e in (x.get("eq") or [])],
                    "colors": [norm(c) for c in (x.get("colors") or [])], "w": num(w)})
    return out


def match_pos(positions, brand, model, trim, year):
    m, t, b = norm(model), norm(trim), norm(brand)
    c = [p for p in positions if p["model"] and (p["model"] == m or p["model"].endswith(" " + m) or m.endswith(p["model"]))]
    if b:
        c = [p for p in c if not p["brand"] or p["brand"] == b] or c
    c2 = [p for p in c if p["trim"] and (p["trim"] == t or t.startswith(p["trim"]) or p["trim"].startswith(t))]
    if year:
        c3 = [p for p in c2 if p["year"] == str(year)]
        c2 = c3 or c2
    return c2[0] if len(c2) >= 1 else None


# ---------- опции комплектации: оснащение паспорта → справочник Ozon ----------
SYN = {
    "Подогрев передних сидений": r"подогрев\w*\s+(передн\w+\s+)?сид|сидень\w+ с подогрев|подогрев\w* сидений водителя",
    "Подогрев задних сидений": r"подогрев\w*.*задн\w* сид|задн\w* сид\w*.*подогрев",
    "Вентиляция передних сидений": r"вентиляц\w*.*(передн\w* )?сид",
    "Обогрев рулевого колеса": r"(обогрев|подогрев)\w*\s+рул",
    "Панорамная крыша": r"панорамн\w* (крыш|люк)|панорамн\w* стекл\w* крыш",
    "Люк": r"\bлюк\b|электролюк",
    "Отделка кожей рулевого колеса": r"рул\w*.*(кож|экокож)|кожан\w* (оплетк|рул)",
    "Память сиденья водителя": r"памят\w*.*сиден\w* водител|сиден\w* водител\w*.*памят",
    "Декоративная подсветка салона": r"(контурн|амбиент|декоративн|атмосферн)\w*\s+(\w+\s+)?подсветк|ambient",
    "Передний центральный подлокотник": r"подлокотник",
    "Адаптивный круиз-контроль": r"адаптивн\w* круиз|\bacc\b",
    "Круиз-контроль": r"(?<!адаптивный )круиз-?контрол",
    "Запуск двигателя с кнопки": r"(кнопк\w*|бесключев\w*).*(запуск|старт)|(запуск|старт)\w*.*кнопк|start.?stop кнопк|keyless",
    "Дистанционный запуск двигателя": r"дистанц\w* запуск|удал\w* запуск",
    "Камера 360°": r"360|кругов\w* обзор",
    "Камера задняя": r"камер\w* заднего вида|задн\w* камер",
    "Камера передняя": r"передн\w* камер",
    "Парктроник задний": r"(задн\w*\s+(датчик|парктрон)|парктрон\w*.*задн|датчик\w* парковки задн|парковочн\w* датчик\w* задн)",
    "Парктроник передний": r"(передн\w*\s+(датчик|парктрон)|парктрон\w*.*передн|датчик\w* парковки передн)",
    "Кондиционер": r"кондиционер",
    "Мультифункциональное рулевое колесо": r"мультифункц\w* рул",
    "Бортовой компьютер": r"бортов\w* компьютер",
    "Электропривод багажника": r"электропривод\w* (двер\w* )?багажник|электропривод\w* пятой двер",
    "Открытие багажника без помощи рук": r"бесконтактн\w* (открыт|багаж)|без помощи рук|hands.?free",
    "Проекционный дисплей": r"проекцион|head.?up|\bhud\b",
    "Система «старт-стоп»": r"старт-?стоп",
    "Система автоматической парковки": r"автоматическ\w* парков|ассистент парков|автопарков",
    "Регулировка руля по вылету": r"рул\w*.*(вылет|4 направлен)",
    "Регулировка руля по высоте": r"рул\w*.*(высот|наклон|2 направлен|4 направлен)",
    "Подрулевые лепестки переключения передач": r"лепестк",
    "Климат-контроль 2-зонный": r"(2|двух|дву)-?\s?(х\s)?зон\w*.*климат|климат\w*.*(2|двух|дву)-?\s?(х\s)?зон",
    "Климат-контроль многозонный": r"(3|4|трех|четырех|много)-?\s?(х\s)?зон",
    "Климат-контроль 1-зонный": r"(1|одно)-?\s?зон\w* климат|климат\w*.*(1|одно)-?\s?зон",
    "Датчик дождя": r"датчик\w* дожд",
    "Датчик света": r"датчик\w* свет",
    "Противотуманные фары": r"противотуман",
    "Система управления дальним светом": r"дальн\w* свет\w*.*(ассистент|автомат|управлен)|(ассистент|автомат)\w*.*дальн\w* свет|ihbc|\bhba\b|ahb",
    "Система адаптивного освещения": r"адаптивн\w* (свет|фар|освещ)|\bafs\b",
    "Автоматический корректор фар": r"корректор фар|автоматическ\w* регулировк\w* фар",
    "Электрообогрев боковых зеркал": r"зеркал\w*.*(обогрев|подогрев)|(обогрев|подогрев)\w*.*зеркал",
    "Электрообогрев лобового стекла": r"(обогрев|подогрев)\w* лобов",
    "Электрообогрев зоны стеклоочистителей": r"(обогрев|подогрев)\w*.*(щеток|стеклоочист|дворник)",
    "Антиблокировочная система (ABS)": r"\babs\b|антиблокиров",
    "Антипробуксовочная система (ASR)": r"\basr\b|\btcs\b|антипробукс|противобукс",
    "Датчик давления в шинах": r"давлени\w* в шин|\btpms\b",
    "Датчик усталости водителя": r"усталост|утомлен|мониторинг\w* (состояни|внимани)\w* водител",
    "Крепление детского кресла (задний ряд) ISOFIX": r"isofix",
    "Подушка безопасности водителя": r"подушк\w* безопасност\w* (водител|фронтальн)|фронтальн\w* подушк",
    "Подушка безопасности пассажира": r"подушк\w* безопасност\w*.*пассажир|фронтальн\w* подушк",
    "Подушки безопасности боковые": r"боков\w* подушк|подушк\w*.*боков",
    "Подушки безопасности оконные (шторки)": r"шторк",
    "Система контроля за полосой движения": r"полос\w* движен|\bldw\b|\blka\b|удержани\w* полос|выезд\w* из полос",
    "Система контроля слепых зон": r"слеп\w* зон|\bbsd\b|\bbsm\b",
    "Система помощи при старте в гору": r"(старт|трогани)\w* (в|на) (гор|подъем|подъём)|\bhhc\b|\bhsa\b",
    "Система помощи при спуске": r"спуск\w* с гор|\bhdc\b",
    "Система стабилизации (ESP)": r"\besp\b|стабилизац|курсов\w* устойчив",
    "Иммобилайзер": r"иммобилайзер",
    "Сигнализация": r"сигнализац",
    "Центральный замок": r"центральн\w* замок|центральн\w* замк",
    "Android Auto": r"android ?auto",
    "CarPlay": r"car ?play",
    "Bluetooth": r"bluetooth",
    "USB": r"\busb\b",
    "Беспроводная зарядка для смартфона": r"беспроводн\w* заряд",
    "Голосовое управление": r"голосов\w* (управлен|помощник|ассистент)",
    "Навигационная система": r"навигац",
    "Мультимедиа система с ЖК-экраном": r"(мультимеди|информационно-развлекательн)\w*.*(экран|дисплей|сенсор)|(сенсорн|цветн)\w* (экран|дисплей)",
    "Премиальная аудиосистема": r"(sony|bose|harman|infinity|yamaha|премиальн\w* аудио)",
    "Аудиосистема": r"аудиосистем|динамик",
    "Розетка 12V": r"12\s?в|12\s?v",
    "Розетка 220V": r"220\s?в|220\s?v",
    "Яндекс Авто": r"яндекс",
    "Легкосплавные диски": r"легкосплав|литые|алюмин\w* (литые )?диск",
    "Рейлинги на крыше": r"рейлинг",
    "Двухцветная окраска кузова": r"двухцветн|двухтонов|контрастн\w* крыш",
    "Полноразмерное запасное колесо": r"полноразмерн\w* запас",
    "Докатка": r"докатк|временн\w* запасн|малоразмерн\w* запас",
    "Защита картера": r"защит\w* картер",
    "Фаркоп": r"фаркоп|тягово-сцепн",
    "Пневмоподвеска": r"пневмоподвеск",
}
LIGHT = [(r"галоген", "Галогенные фары"), (r"ксенон|биксенон", "Ксеноновые/Биксеноновые фары"),
         (r"лазер", "Лазерные фары"), (r"светодиод\w*\s+(\w+\s+)?(фар|головн|ближн|дальн)|led[- ]фар|матрич", "Светодиодные фары")]
MATERIAL = [(r"алькантар", "Алькантара"), (r"велюр", "Велюр"),
            (r"комбинир|комбинац|натуральн\w* и искусствен|кож\w* и ткан|ткан\w* и (эко)?кож", "Комбинированный"),
            (r"экокож|искусствен\w* кож|эко кож", "Искусственная кожа"),
            (r"натуральн\w* кож|кожан\w* (салон|обивк)|салон\w* из кож|обивк\w*\s+(сидений\s+)?кож|кож\w* (nappa|наппа)", "Кожа"),
            (r"ткан", "Ткань")]


def options_for(eq, allowed_by_col):
    text = [norm(e) for e in eq]
    res = {}
    for col, allowed in allowed_by_col.items():
        got = []
        if col == "Диски":
            for t in text:
                m = (re.search(r"диск\w*\D{0,25}?\b(1[2-9]|2[0-8])\b", t) or re.search(r"\b(1[2-9]|2[0-8])\s?(дюйм|″|˝)", t)
                     or re.search(r"\br\s?(1[2-9]|2[0-8])\b", t))
                if m:
                    got = [m.group(1)]
                    break
        elif col == "Вид фар":
            for pat, val in LIGHT:
                if any(re.search(pat, t) for t in text):
                    got = [val]
                    break
        elif col == "Материал салона":
            for pat, val in MATERIAL:
                if any(re.search(pat, t) for t in text):
                    got = [val]
                    break
        else:
            for val in sorted(allowed):
                pat = SYN.get(val)
                if pat and any(re.search(pat, t) for t in text):
                    got.append(val)
        got = [g for g in got if g in allowed]
        if col.startswith("Климат") and len(got) > 1:
            got = got[:1]
        if got:
            res[col] = got
    return res


# ---------- проверка ----------
def check(sh, positions, source=None):
    errs, warns, info = [], [], []
    A = lambda i: sh.get(i, sh.aj)
    n = len(sh.rows)
    info.append(f"{sh.mp.upper()}: {n} строк, колонок {len(sh.col)}; паспортов позиций: {len(positions)}")

    # E1 обязательные
    for h, j in sh.required():
        empty = [A(i) for i in sh.rows if sh.get(i, j) in (None, "")]
        if empty:
            errs.append(f"E1 «{h}» пусто в {len(empty)}/{n}: {', '.join(map(str, empty[:5]))}{' …' if len(empty) > 5 else ''}")
    for h, j in sh.col.items():
        if any(h.startswith(p) for p in PRICE_COLS):
            c = sum(1 for i in sh.rows if sh.get(i, j) not in (None, ""))
            if c < n and h.endswith("*"):
                warns.append(f"цены: «{h}» заполнено {c}/{n} (по решению CPO 23.10 цены не ставим; менеджеры отмечают, что это влияет на рейтинг)")

    # E2/E3 вес и габариты
    if sh.mp == "ozon":
        wcols = [(sh.find("Вес в упаковке, г"), 1000), (sh.find("Вес товара, г"), 1000)]
        dims = {"Длина": sh.find("Длина упаковки, мм"), "Ширина": sh.find("Ширина упаковки, мм"), "Высота": sh.find("Высота упаковки, мм")}
        dk = 1
    else:
        wcols = [(sh.find("Вес с упаковкой (кг)"), 1), (sh.find("Вес (кг)"), 1)]
        dims = {"Длина": sh.find("Длина упаковки"), "Ширина": sh.find("Ширина упаковки"), "Высота": sh.find("Высота упаковки")}
        dk = 10
    jb, jm, jt, jy = sh.find("Марка автомобиля") or sh.find("Бренд"), sh.find("Модель автомобиля"), sh.find("Комплектация"), sh.find("Год выпуска") or sh.find("Модельный год")
    bad_w = []
    for i in sh.rows:
        pos = match_pos(positions, sh.get(i, jb), sh.get(i, jm), sh.get(i, jt), sh.get(i, jy) or (re.findall(r"20\d\d", str(A(i))) or [""])[-1]) if positions else None
        for j, k in wcols:
            if j is None:
                continue
            v = num(sh.get(i, j))
            if not v:
                bad_w.append(f"{A(i)}: «{sh.head[j]}» пусто")
                continue
            kg = v[0] / k
            if not (W_KG[0] <= kg <= W_KG[1]):
                bad_w.append(f"{A(i)}: «{sh.head[j]}» = {sh.get(i, j)} → {kg:g} кг вне {W_KG[0]}–{W_KG[1]} (единицы?)")
            elif pos and pos["w"]:
                lo, hi = min(pos["w"]), max(pos["w"])
                if not (lo * 0.85 <= kg <= hi * 1.15):
                    bad_w.append(f"{A(i)}: «{sh.head[j]}» {kg:g} кг ≠ паспорт {lo:g}–{hi:g} кг")
        if wcols[0][0] is not None and wcols[1][0] is not None:
            a, b = num(sh.get(i, wcols[0][0])), num(sh.get(i, wcols[1][0]))
            if a and b and a[0] < b[0]:
                bad_w.append(f"{A(i)}: вес в упаковке меньше веса товара")
        for nm, j in dims.items():
            v = num(sh.get(i, j)) if j is not None else None
            lo, hi = DIM_MM[nm]
            if not v or not (lo <= v[0] * dk <= hi):
                errs.append(f"E3 {A(i)}: {nm.lower()} упаковки = {sh.get(i, j)} вне {lo}–{hi} мм")
    if bad_w:
        errs.append(f"E2 вес — {len(bad_w)} проблем: " + "; ".join(bad_w[:8]) + (" …" if len(bad_w) > 8 else ""))

    # E4/E5 опции и справочник Ozon
    if sh.mp == "ozon":
        for col in OZON_OPTIONS:
            j = sh.find(col)
            if j is None:
                continue
            c = sum(1 for i in sh.rows if sh.get(i, j) not in (None, ""))
            if c < n:
                msg = f"«{col}» заполнено {c}/{n} (опции комплектации влияют на рейтинг карточки)"
                (errs.append("E4 " + msg) if col in OZON_CORE and not col.startswith("Климат") else warns.append(msg + " — проверьте, есть ли такое оснащение"))
        for j, allowed in sh.valid.items():
            bad = []
            for i in sh.rows:
                v = sh.get(i, j)
                if v in (None, ""):
                    continue
                parts = [p.strip() for p in str(v).split(";") if p.strip()]
                miss = [p for p in parts if p not in allowed and str(num(p) and int(num(p)[0])) not in allowed]
                if miss:
                    bad.append(f"{A(i)}: {', '.join(miss)[:60]}")
            if bad:
                msg = f"«{sh.head[j]}» не из справочника: " + "; ".join(bad[:4]) + (" …" if len(bad) > 4 else "")
                # марка/модель/комплектация сверяются ozon_dict.py (лист validation шаблона бывает неполным) — предупреждение
                if any(str(sh.head[j]).startswith(k) for k in ("Марка", "Модель", "Комплектация", "Бренд")):
                    warns.append(msg + " — сверить через ozon_dict.py --match")
                else:
                    errs.append("E5 " + msg)

    # E6 цвета
    jc = sh.find("Название цвета")
    jcol = sh.find("Цвет товара") or sh.find("Цвет автомобиля") or sh.find("Цвет")
    jp = sh.find("Ссылка на главное фото") if sh.mp == "ozon" else sh.find("Фото")
    names = {}
    if jc is not None:
        all_tr = {translit(sh.get(i, jc)) for i in sh.rows if sh.get(i, jc)}
        by_photo = {}
        for i in sh.rows:
            cname = sh.get(i, jc)
            if not cname:
                continue
            url = str(sh.get(i, jp) or "").split(";")[0].split(" ")[0]
            if url:
                by_photo.setdefault(url, set()).add(norm(cname))
                low = re.sub(r"[^a-z]", "", url.lower())
                me = translit(cname)
                others = [t for t in all_tr if t and t != me and len(t) > 3 and t in low and t not in me and not me.startswith(t[:5])  # папка «CHernyy» ≈ «Черная жемчужина» дилера
                          and difflib.SequenceMatcher(None, t, me).ratio() < 0.8]  # «огненно-красный» ≈ «огненный красный» — не ошибка
                if me and me not in low and others:
                    errs.append(f"E6 {A(i)}: цвет строки «{cname}», а в ссылке главного фото — другой цвет")
            pos = match_pos(positions, sh.get(i, jb), sh.get(i, jm), sh.get(i, jt), "") if positions else None
            if pos and pos["colors"] and norm(cname) not in pos["colors"] and not any(norm(cname) in c or c in norm(cname) for c in pos["colors"]):
                names.setdefault(f"{sh.get(i, jm)} {sh.get(i, jt)}", set()).add(str(cname))
        for url, cs in by_photo.items():
            if len(cs) > 1:
                errs.append(f"E6 одно главное фото на разные цвета ({', '.join(sorted(cs))}): …{url[-60:]}")
        for k, cs in names.items():
            errs.append(f"E6 цвета нет у комплектации по паспорту: {k} — {', '.join(sorted(cs))}")
    if jcol is not None and jcol in sh.valid:
        pass  # проверено в E5

    # E7 дубли
    seen, dup = set(), []
    for i in sh.rows:
        a = str(A(i)).strip()
        if a in seen:
            dup.append(a)
        seen.add(a)
    if dup:
        errs.append(f"E7 дубли артикулов: {', '.join(dup[:6])}")

    # E8 сверка с Excel дилера
    if source:
        src = Sheet(source)
        sj = {k: src.find(k) for k in ("Марка автомобиля", "Бренд", "Модель автомобиля", "Комплектация", "Название цвета")}
        mine = {str(A(i)).strip(): i for i in sh.rows}
        miss, diff = [], []
        for i in src.rows:
            a = str(src.get(i, src.aj)).strip()
            if a not in mine:
                miss.append(a)
                continue
            for k, j in sj.items():
                jj = sh.find(k)
                if j is None or jj is None:
                    continue
                if norm(src.get(i, j)) and norm(src.get(i, j)) != norm(sh.get(mine[a], jj)):
                    diff.append(f"{a}: {k} «{src.get(i, j)}» → «{sh.get(mine[a], jj)}»")
        if miss:
            errs.append(f"E8 нет строк из Excel дилера: {len(miss)} ({', '.join(miss[:5])}{' …' if len(miss) > 5 else ''})")
        if diff:
            errs.append(f"E8 расхождения с Excel дилера: {len(diff)}: " + "; ".join(diff[:6]) + (" …" if len(diff) > 6 else ""))
        info.append(f"сверка с Excel дилера: {len(src.rows)} строк, нет {len(miss)}, расхождений {len(diff)}")
    return errs, warns, info


def fix(sh, positions):
    log = []
    jb, jm, jt = sh.find("Марка автомобиля") or sh.find("Бренд"), sh.find("Модель автомобиля"), sh.find("Комплектация")
    key = lambda i: (norm(sh.get(i, jb)), norm(sh.get(i, jm)), norm(sh.get(i, jt)))
    # 1) одинаковые для модели+комплектации поля — с соседних строк (вес, ТН ВЭД, габариты)
    same = ["Вес в упаковке, г", "Вес товара, г", "ТН ВЭД коды ЕАЭС", "Вес (кг)", "Вес с упаковкой (кг)", "Код ТН ВЭД"]
    for nm in same:
        j = sh.find(nm)
        if j is None:
            continue
        donor = {}
        for i in sh.rows:
            if sh.get(i, j) not in (None, ""):
                donor.setdefault(key(i), sh.get(i, j))
        c = 0
        for i in sh.rows:
            if sh.get(i, j) in (None, "") and key(i) in donor:
                sh.set(i, j, donor[key(i)]); c += 1
        if c:
            log.append(f"«{nm}»: {c} строк заполнено с той же модели и комплектации")
    # 2) вес из паспорта
    wc = [("Вес в упаковке, г", 1000), ("Вес товара, г", 1000), ("Вес с упаковкой (кг)", 1), ("Вес (кг)", 1)]
    c = 0
    for i in sh.rows:
        pos = match_pos(positions, sh.get(i, jb), sh.get(i, jm), sh.get(i, jt), "")
        if not pos or not pos["w"]:
            continue
        for nm, k in wc:
            j = sh.find(nm)
            if j is not None and sh.get(i, j) in (None, ""):
                sh.set(i, j, int(round(max(pos["w"]) * k))); c += 1
    if c:
        log.append(f"вес из паспорта позиции (верхняя граница снаряжённой массы): {c} ячеек")
    # 3) опции комплектации из оснащения паспорта
    if sh.mp == "ozon" and positions:
        allowed = {col: sh.valid.get(sh.find(col), set()) for col in OZON_OPTIONS if sh.find(col) is not None}
        filled, nomatch = 0, set()
        for i in sh.rows:
            pos = match_pos(positions, sh.get(i, jb), sh.get(i, jm), sh.get(i, jt), "")
            if not pos or not pos["eq"]:
                nomatch.add(f"{sh.get(i, jm)} {sh.get(i, jt)}")
                continue
            for col, vals in options_for(pos["eq"], allowed).items():
                j = sh.find(col)
                if sh.get(i, j) in (None, ""):
                    sh.set(i, j, ";".join(vals)); filled += 1
        log.append(f"опции комплектации из оснащения паспорта: {filled} ячеек" + (f"; нет паспорта/оснащения: {', '.join(sorted(nomatch))[:200]}" if nomatch else ""))
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--positions")
    ap.add_argument("--source")
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    x = Path(a.xlsx)
    positions = load_positions(x, a.positions)
    sh = Sheet(x)
    lines = []
    if a.fix:
        log = fix(sh, positions)
        out = x.with_name(x.stem + "_заполнено" + x.suffix)
        sh.wb.save(out)
        lines += ["## Дозаполнено", *[f"- {l}" for l in log], f"- файл: {out.name}", ""]
        sh = Sheet(out)
    errs, warns, info = check(sh, positions, a.source)
    lines += ["## Итог", *[f"- {i}" for i in info],
              f"- блокирующих ошибок: {len(errs)}, предупреждений: {len(warns)}", ""]
    if errs:
        lines += ["## Ошибки (выдавать нельзя)", *[f"- {e}" for e in errs], ""]
    if warns:
        lines += ["## Предупреждения", *[f"- {w}" for w in warns], ""]
    text = f"# Проверка Excel — {sh.path.name}\n\n" + "\n".join(lines)
    order = next((p for p in [x.parent, *x.parents] if (p / "03 Контроль").is_dir()), None)
    if order:
        (order / "03 Контроль" / f"Проверка Excel — {sh.path.stem}.md").write_text(text, encoding="utf-8")
    print(text if not a.quiet else f"{sh.path.name}: ошибок {len(errs)}, предупреждений {len(warns)}")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
