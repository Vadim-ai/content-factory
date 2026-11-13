#!/usr/bin/env python3
"""Чек-лист требований задачи — пакет не уходит, пока каждое требование не отмечено (CPO 13.11).

  python3 Интеграции/requirements.py extract "<папка заказа>"   # из задачи, комментариев, вложений + выученные пункты
  python3 Интеграции/requirements.py mark "<папка>" R3 done "все 99 позиций, слайд 01"   # или na "<почему не применимо>"
  python3 Интеграции/requirements.py add "<папка>" "текст требования" [--source comment]
  python3 Интеграции/requirements.py check "<папка>"     # exit 1, если есть open; печатает блок для комментария Kaiten
Файл: «03 Контроль/requirements.json». Комментарий к пакету = блок «Требования задачи → как выполнено» из check.
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATTERNS = [
    (r"референс|в таком стиле|в стиле|как в пример|стилистик", "Стиль по референсу из задачи перенесён на все слайды 01–08"),
    (r"все цвет|всех цвет|по всем цвет", "Все цвета каждой комплектации"),
    (r"все модел|все комплектац|весь модельный ряд|всех модел", "Все модели и комплектации из задачи"),
    (r"тёмн|темн\w* (вариант|дизайн|тем)|чёрн\w* (вариант|дизайн)", "Тема дизайна — как в задаче (тёмная / светлая), без смешения"),
    (r"светл\w* (вариант|дизайн|тем)", "Тема дизайна — как в задаче (светлая / тёмная), без смешения"),
    (r"живые фото|фотобанк|фото дилер|реальные фото", "Живые фото дилера — использовать или исключить строго по задаче"),
    (r"в одну сторону|направлен|ракурс", "Все авто на главных смотрят в одну сторону, один ракурс"),
    (r"утп|преимуществ", "УТП из задачи на слайдах"),
    (r"11\.11|акци|скидк|подар", "Акция / подарки из задачи на слайдах (только подтверждённые)"),
    (r"вертикальн", "Формат — вертикальный 1086×1448"),
    (r"структур|последовательност", "Одинаковая структура слайдов у всех комплектаций модели"),
    (r"по смыслу|оптика.*оптик", "Фото на слайдах строго по смыслу подписи"),
    (r"фальшномер|номерн\w* рамк|номер", "Номерной знак / рамка — как в задаче"),
    (r"вес|габарит", "Вес и габариты в Excel заполнены и сверены (excel_check)"),
]
FILE_RULES = [
    (r"\.(xlsx|xls)$", "Каждая строка Excel дилера = карточка; модель, комплектация, цвет, артикул — дословно (cards_check = 0)"),
    (r"(брендбук|corporate|стил|guide|руководств)", "Соблюдён брендбук из вложения (шрифты, цвета, логотип бренда)"),
    (r"(лого|logo)", "Логотип дилера из вложения — файлом, светлый и тёмный варианты"),
    (r"(референс|пример|ref)", "Стиль по референсу из вложения перенесён на все слайды"),
    (r"\.(mp4|mov)$", "Видео / анимация — по референсу из вложения"),
]


def path(od):
    return Path(od) / "03 Контроль" / "requirements.json"


def load(od):
    p = path(od)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def save(od, items):
    p = path(od)
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def comments(kid):
    try:
        sys.path.insert(0, str(HERE))
        import kaiten_sync as ks  # чтение, без записи
        cs = ks.api(f"/cards/{kid}/comments") or []
        return [c.get("text", "") for c in cs if not ks.is_bot(c.get("text", ""))]
    except Exception:
        return []


def cmd_extract(a):
    od = Path(a.order)
    items = load(od)
    have = {i["text"] for i in items}
    z = od / "00 От дилера" / "заявка_kaiten.json"
    order = json.loads(z.read_text(encoding="utf-8")).get("order", {}) if z.exists() else {}
    texts = [("задача", order.get("description") or ""), ("задача", order.get("task") or "")]
    texts += [("комментарий", t) for t in comments(order.get("kaiten_id"))] if order.get("kaiten_id") else []
    new = []

    def add(text, src):
        if text not in have:
            have.add(text)
            new.append({"id": f"R{len(items) + len(new) + 1}", "text": text, "source": src, "status": "open"})

    for src, t in texts:
        low = t.lower().replace("ё", "е")
        for pat, req in PATTERNS:
            if re.search(pat, low):
                add(req, src)
    files = order.get("files") or [p.name for p in (od / "00 От дилера").glob("*") if p.is_file()]
    for f in files:
        for pat, req in FILE_RULES:
            if re.search(pat, f.lower()):
                add(f"{req} — «{f}»", "вложение")
    if order.get("marketplaces"):
        add(f"Маркетплейсы: {', '.join(order['marketplaces'])}", "задача")
    dfl = HERE / "learn" / "checklist_defaults.json"
    for d in (json.loads(dfl.read_text(encoding="utf-8")) if dfl.exists() else []):
        add(d["text"], f"урок {d.get('from', '')}".strip())
    items += new
    save(od, items)
    print(f"требований: {len(items)} (новых {len(new)})")
    for i in items:
        print(f"  {i['id']} [{i['status']}] {i['text']}  ({i['source']})")


def cmd_mark(a):
    items = load(a.order)
    for i in items:
        if i["id"] == a.rid:
            i["status"], i["evidence"] = a.status, a.evidence
            save(a.order, items)
            print(f"{a.rid}: {a.status}")
            return
    sys.exit("нет такого требования")


def cmd_add(a):
    items = load(a.order)
    items.append({"id": f"R{len(items) + 1}", "text": a.text, "source": a.source, "status": "open"})
    save(a.order, items)
    print(items[-1]["id"])


def cmd_check(a):
    items = load(a.order)
    if not items:
        print("requirements.json нет — сначала extract")
        sys.exit(1)
    op = [i for i in items if i["status"] == "open"]
    print("Требования задачи → как выполнено:")
    for i in items:
        mark = {"done": "✓", "na": "—", "open": "✗"}[i["status"]]
        print(f"{mark} {i['text']}" + (f": {i['evidence']}" if i.get("evidence") else ""))
    if op:
        print(f"\nНЕ ОТМЕЧЕНО {len(op)}: пакет не отправлять.")
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("extract"); e.add_argument("order")
    m = sp.add_parser("mark"); m.add_argument("order"); m.add_argument("rid"); m.add_argument("status", choices=["done", "na"]); m.add_argument("evidence")
    d = sp.add_parser("add"); d.add_argument("order"); d.add_argument("text"); d.add_argument("--source", default="CPO/менеджер")
    c = sp.add_parser("check"); c.add_argument("order")
    a = ap.parse_args()
    {"extract": cmd_extract, "mark": cmd_mark, "add": cmd_add, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
