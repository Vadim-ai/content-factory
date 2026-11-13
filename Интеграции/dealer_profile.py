#!/usr/bin/env python3
"""Профиль дилера — всё, что дилер или менеджер однажды уточнил, применяется к следующему заказу без новой правки (CPO 13.11).

  python3 Интеграции/dealer_profile.py build            # собрать профили из всех заказов и базы уроков
  python3 Интеграции/dealer_profile.py show "<дилер>"   # профиль для приёма заказа (читать на узле 0 и перед узлом 2)
  python3 Интеграции/dealer_profile.py note "<дилер>" "<что запомнить>"   # дописать вручную (решение менеджера/CPO)
Файлы: Интеграции/dealers/<slug>.json — заказы, бренды, логотипы (файлы из «00 От дилера»), стиль/референсы, тема,
правки прошлых заказов (из learn/lessons.jsonl), заметки.
"""
import datetime as dt, json, re, sys, unicodedata
from pathlib import Path

INT = Path(__file__).resolve().parent
ORD = INT.parent / "00 Заказы"
DD = INT / "dealers"
LOGO = re.compile(r"лого|logo|знак", re.I)
STYLE = re.compile(r"референс|ref|стил|style|брендбук|guide|руководств|corporate", re.I)


NOISE = r"\b(ооо|ао|зао|пао|ип|дилер|официальный|rich|рич|нативный|баннер|карточки|карточка|заглавная|озон|ozon|wb|вб|" \
        r"tenet|тенет|plus|плюс|omoda|jaecoo|jeland|jaland|changan|чанган|deepal|haval|хавал|gac|geely|belgee|sollers|соллерс|jetour|джетур|rox|oj|оджей|" \
        r"\d+[.]\d+(?:[.]\d+)?|\d+)\b"


def clean(s):
    s = unicodedata.normalize("NFC", str(s or "")).replace("ё", "е")
    s = re.sub(NOISE, " ", s, flags=re.I)
    return " ".join(w for w in re.split(r"[\s\-_&,]+", s) if w)[:60] or str(s)


def slug(s):
    s = clean(s).lower()
    s = " ".join(s.split()[:2])
    s = re.sub(r"[«»\"'()]", " ", s)
    return re.sub(r"[^a-zа-я0-9]+", "-", s).strip("-")


def dealer_of(od):
    z = od / "00 От дилера" / "заявка_kaiten.json"
    if z.exists():
        o = json.loads(z.read_text(encoding="utf-8")).get("order", {})
        if o.get("dealer"):
            return o
    return {"dealer": re.split(r"[_]", od.name)[0].replace("-", " "), "brand": "", "files": []}


def build():
    DD.mkdir(exist_ok=True)
    lessons = [json.loads(l) for l in (INT / "learn" / "lessons.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
        if (INT / "learn" / "lessons.jsonl").exists() else []
    prof = {}
    for od in sorted(p for p in ORD.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        o = dealer_of(od)
        name = re.sub(r"\s+", " ", str(o.get("dealer") or "")).strip()
        if not name or re.search(r"тест|test|базов|осенн", name, re.I):
            continue
        name = " ".join(clean(name.split("(")[0]).split()[:2]) or name
        s = slug(name.split("(")[0])
        p = prof.setdefault(s, {"dealer": name, "aliases": [], "orders": [], "brands": [], "logos": [], "style_files": [],
                                "theme": None, "reworks": [], "notes": []})
        if name not in p["aliases"]:
            p["aliases"].append(name)
        p["orders"].append(od.name)
        for b in re.split(r"[,&/]+", str(o.get("brand") or "")):
            if b.strip() and b.strip().upper() not in p["brands"]:
                p["brands"].append(b.strip().upper())
        for f in sorted((od / "00 От дилера").glob("*")) if (od / "00 От дилера").is_dir() else []:
            rel = str(f.relative_to(ORD))
            if LOGO.search(f.name) and f.suffix.lower() in (".png", ".svg", ".jpg", ".jpeg", ".pdf", ".ai", ".eps"):
                p["logos"].append(rel)
            elif STYLE.search(f.name):
                p["style_files"].append(rel)
        for l in lessons:
            if l.get("order") == od.name and l.get("kind") == "rework":
                p["reworks"].append({"date": l["ts"][:10], "order": od.name, "manager": l.get("manager"), "reasons": l.get("reasons"), "note": l.get("note")})
                t = (l.get("note") or "").lower()
                if "только тёмн" in t or "только темн" in t or "тёмн" in t and "утвержд" in t:
                    p["theme"] = "тёмная"
                elif "светл" in t and ("выбрал" in t or "согласован" in t):
                    p["theme"] = "светлая"
    for s, p in prof.items():
        f = DD / f"{s}.json"
        if f.exists():  # ручные заметки сохраняем
            old = json.loads(f.read_text(encoding="utf-8"))
            p["notes"] = old.get("notes", [])
            p["theme"] = old.get("theme_manual") or p["theme"]
            if old.get("theme_manual"):
                p["theme_manual"] = old["theme_manual"]
        p["updated"] = dt.date.today().isoformat()
        f.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    rep = sorted(prof.values(), key=lambda p: -len(p["orders"]))
    for p in rep:
        print(f"{p['dealer']}: заказов {len(p['orders'])}, логотипов {len(p['logos'])}, стиль/брендбук {len(p['style_files'])}, правок {len(p['reworks'])}, тема {p['theme'] or '—'}")


def find(name):
    s = slug(name)
    for f in DD.glob("*.json"):
        p = json.loads(f.read_text(encoding="utf-8"))
        if f.stem == s or s in f.stem or f.stem in s or any(slug(a) == s for a in p.get("aliases", [])):
            return f, p
    return None, None


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "build":
        build()
    elif a[0] == "show":
        f, p = find(a[1])
        if not p:
            sys.exit(f"профиля «{a[1]}» нет — новый дилер")
        print(f"# {p['dealer']} — {len(p['orders'])} заказ(ов), бренды: {', '.join(p['brands'])}")
        print(f"- тема: {p.get('theme') or 'не выбрана'}")
        print(f"- логотипы: {', '.join(p['logos'][-4:]) or 'НЕТ — спросить файл (светлый и тёмный)'}")
        if p["style_files"]:
            print(f"- стиль/брендбук: {', '.join(p['style_files'][-4:])}")
        for r in p["reworks"][-6:]:
            print(f"- правка {r['date']} ({r.get('manager') or ''}): {r.get('note')}")
        for n in p.get("notes", []):
            print(f"- заметка: {n}")
    elif a[0] == "note":
        f, p = find(a[1])
        if not p:
            sys.exit("нет профиля")
        p.setdefault("notes", []).append(f"{dt.date.today().isoformat()}: {a[2]}")
        if re.search(r"тема\s*[:—-]\s*(тёмн|темн)", a[2], re.I):
            p["theme_manual"] = "тёмная"
        elif re.search(r"тема\s*[:—-]\s*светл", a[2], re.I):
            p["theme_manual"] = "светлая"
        f.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        print("записано")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
