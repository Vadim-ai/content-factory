#!/usr/bin/env python3
"""База бренда — позиции, ТТХ, цвета, оснащение собираются один раз и переиспользуются всеми заказами (CPO 13.11).

  python3 Интеграции/brand_base.py build                       # пересобрать базы из лучших заказов (SOURCES ниже)
  python3 Интеграции/brand_base.py add "<папка заказа>" BRAND  # дописать/обновить базу позициями заказа (после согласования)
  python3 Интеграции/brand_base.py show BRAND                  # сводка: модели, комплектации, цвета, свежесть
  python3 Интеграции/brand_base.py export BRAND "<папка заказа>" [--models T7,T8]   # positions.json заказа из базы
Файлы: Интеграции/brands/<BRAND>.json. Схема позиции: brand, model, trim, mod, year, hp, volume_l, kpp, drive, engine,
body, seats, dims_mm[Д,Ш,В], weight_kg, colors[], color_imgs{цвет: файл assets}, eq[], source, from_order, updated.
Узел 1: сначала база (`export`), с офсайта дособирать только недостающее или устаревшее (> 30 дней) — затем `add`.
"""
import datetime as dt, json, re, sys
from pathlib import Path

INT = Path(__file__).resolve().parent
ROOT = INT.parent
ORD = ROOT / "00 Заказы"
BD = INT / "brands"
# лучшие источники по брендам (новее — позже: перезаписывают)
SOURCES = [
    ("Автокласс_TENET_27.10.2026", "TENET"), ("EXPOCAR_TENET_29.10.2026", "TENET"), ("TENET-базовые-карточки-для-озон__12.11.2026", "TENET"),
    ("Тенет-плюс-базовые-карточки__28.10.2026", "TENET PLUS"),
    ("Автопрестиж-КМВ_OMODA&JAECOO_09.11.2026", None), ("Рольф-Химки-Ясенево-Полюстрово_OJ_10.11.2026", None), ("Автопрестиж-Пермь_OMODA&JAECOO&JELAND_10.11.2026", None),
    ("Агат-Changan__26.10.2026", None), ("Автокласс_GAC_26.10.2026", "GAC"), ("Автокласс-Соллерс__26.10.2026", "SOLLERS"),
    ("Арконт-ROX__26.10.2026", "ROX"), ("Синтегро-212_OZON_05.11.2026", "BAW"), ("УАЗ-базовые-карточки__28.10.2026", "УАЗ"),
    ("Оками_ДЖЕТУР И ЧАНГАН_11.11.2026", None),
]


def nums(s):
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", str(s or "").replace(" ", "").replace(" ", ""))]


def norm_pos(x, brand, order, ts):
    ex = x.get("extra") or {}
    dims = nums(x.get("dims_mm") or x.get("dims"))
    w = nums(x.get("curb_kg") or ex.get("Снаряжённая масса, кг") or ex.get("Масса, кг"))
    cols = x.get("colors") or []
    cols = [c if isinstance(c, str) else (c.get("name") or c.get("folder") or "") for c in cols]
    return {k: v for k, v in {
        "brand": str(x.get("brand") or brand or "").upper().replace("CHANGAN UNI", "CHANGAN"),
        "model": x.get("model"), "trim": x.get("trim"), "mod": x.get("mod") or x.get("engine"),
        "year": int(nums(x.get("year"))[0]) if nums(x.get("year")) else None,
        "hp": x.get("hp") or x.get("power_hp"), "volume_l": x.get("vol") or x.get("volume_l"),
        "kpp": x.get("kpp") or x.get("transmission"), "drive": x.get("drive"), "engine": x.get("fuel"),
        "body": x.get("body"), "seats": x.get("seats"),
        "dims_mm": [int(v) for v in dims[:3]] if len(dims) >= 3 else None,
        "weight_kg": int(max(w)) if w else None,
        "colors": [c for c in cols if c], "color_imgs": x.get("color_imgs") or x.get("color_files") or {},
        "eq": x.get("eq") or [], "source": x.get("src") or x.get("source"), "from_order": order, "updated": ts,
    }.items() if v not in (None, "", [], {})}


def load_order(folder):
    od = ORD / folder
    out = []
    for f in sorted((od).glob("01 Паспорт*/positions*.json")):
        if re.search(r"\.(v\d+|bak)|_v\d|_excel|okami\.json$", f.name):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            d = d.get("positions") or [y for v in d.values() if isinstance(v, list) for y in v]
        out += [y for y in d if isinstance(y, dict) and y.get("model")]
    ts = dt.date.fromtimestamp(max((f.stat().st_mtime for f in od.glob("01 Паспорт*/*.json")), default=0)).isoformat()
    return out, ts


def key(p):
    return tuple(str(p.get(k) or "").lower() for k in ("brand", "model", "trim", "mod", "year"))


def merge(base, items):
    idx = {key(p): i for i, p in enumerate(base)}
    for p in items:
        k = key(p)
        if k in idx:
            old = base[idx[k]]
            if not p.get("eq") and old.get("eq"):  # источник без оснащения не затирает оснащение
                p["eq"] = old["eq"]
            p["colors"] = list(dict.fromkeys((old.get("colors") or []) + (p.get("colors") or [])))
            base[idx[k]] = {**old, **p}
        else:
            # позиция только с оснащением (без ТТХ) — дописать оснащение к той же модели/комплектации
            same = [b for b in base if (b.get("brand"), str(b.get("model")).lower(), str(b.get("trim")).lower()) ==
                    (p.get("brand"), str(p.get("model")).lower(), str(p.get("trim")).lower())]
            if same and not p.get("hp"):
                for b in same:
                    b.setdefault("eq", p.get("eq", []))
                continue
            idx[k] = len(base)
            base.append(p)
    return base


def save(brand, items):
    BD.mkdir(exist_ok=True)
    (BD / f"{brand}.json").write_text(json.dumps({"brand": brand, "updated": dt.date.today().isoformat(), "positions": items},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")


def load(brand):
    f = BD / f"{brand}.json"
    return json.loads(f.read_text(encoding="utf-8"))["positions"] if f.exists() else []


def cmd_add(folder, brand=None):
    raw, ts = load_order(folder)
    by = {}
    for x in raw:
        p = norm_pos(x, brand, folder, ts)
        if p.get("brand"):
            by.setdefault(p["brand"], []).append(p)
    for b, items in by.items():
        save(b, merge(load(b), items))
    return {b: len(v) for b, v in by.items()}


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "build":
        for f in BD.glob("*.json") if BD.exists() else []:
            f.unlink()
        rep = {}
        for folder, brand in SOURCES:
            if (ORD / folder).exists():
                for b, n in cmd_add(folder, brand).items():
                    rep[b] = rep.get(b, 0) + n
        for b in sorted(rep):
            items = load(b)
            print(f"{b}: {len(items)} позиций, {len({p['model'] for p in items})} моделей, с оснащением {sum(1 for p in items if p.get('eq'))}, с весом {sum(1 for p in items if p.get('weight_kg'))}, с цветами {sum(1 for p in items if p.get('colors'))}")
    elif a[0] == "add":
        print(cmd_add(a[1], a[2] if len(a) > 2 else None))
    elif a[0] == "show":
        items = load(a[1])
        today = dt.date.today()
        for m in sorted({p["model"] for p in items}):
            ps = [p for p in items if p["model"] == m]
            age = max((today - dt.date.fromisoformat(p.get("updated", "2000-01-01"))).days for p in ps)
            print(f"{m}: {len(ps)} поз. ({', '.join(sorted({str(p.get('trim')) for p in ps}))}); цвета: {len({c for p in ps for c in p.get('colors', [])})}; обновлено {age} дн. назад{' — УСТАРЕЛО, сверить с офсайтом' if age > 30 else ''}")
    elif a[0] == "export":
        items = load(a[1])
        if "--models" in a:
            ms = {m.strip().lower() for m in a[a.index("--models") + 1].split(",")}
            items = [p for p in items if str(p["model"]).lower() in ms]
        od = ORD / a[2] if not Path(a[2]).is_absolute() and not a[2].startswith("00 ") else Path(a[2])
        out = od / "01 Паспорт модели" / "positions.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(items)} позиций → {out}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
