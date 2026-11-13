#!/usr/bin/env python3
"""База уроков конвейера и еженедельное ретро — самообучение (CPO 13.11).

Цикл: событие → разбор (add) → анализ раз в неделю (report) → решение CPO (decide) → внедрение → проверка через 2 недели.

  python3 Интеграции/learn.py add --order <папка> --kaiten <id> --kind rework --reason style,logo --post 2 \
        --manager "М. Пономарев" --in-task yes --note "стиль по референсу"      # каждая правка менеджера
  python3 Интеграции/learn.py add --order <папка> --kind approved --rounds 1    # каждое «Согласовано»
  python3 Интеграции/learn.py add --kind failure --reason process --note "исполнитель без Mac"   # сбой
  python3 Интеграции/learn.py classify "текст правки"     # подсказать причины по тексту
  python3 Интеграции/learn.py report [--days 7]           # метрики, повторы, предложения → Отчеты/Ретро <дата>.md
  python3 Интеграции/learn.py decide <P-id> approve|reject ["комментарий CPO"]
  python3 Интеграции/learn.py defaults                    # пункты чек-листа, выученные из одобренных уроков

Правила конвейера (памятка, код) меняются ТОЛЬКО после decide approve. Агенты промпты задач не меняют.
"""
import argparse, collections, datetime as dt, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LD = Path(__file__).resolve().parent / "learn"
LESSONS, PROPOSALS, DEFAULTS = LD / "lessons.jsonl", LD / "proposals.jsonl", LD / "checklist_defaults.json"

REASONS = {
    "style": ("Стиль по референсу / брендбуку не перенесён", r"референс|стилистик|в таком стиле|в стиле|брендбук|фирменн\w* стил|editorial"),
    "coverage": ("Не все модели, комплектации, цвета, позиции", r"все цвет|всех цвет|все модел|все комплектац|по одному цвет|весь ряд|модельн\w* ряд|без пары|строк"),
    "logo": ("Логотип и брендинг дилера", r"логотип|лого\b|забрендиру|брендир|фальшномер"),
    "cover": ("Обложка: реализм, ракурс, атмосфера, направление", r"обложк|главн\w* (изображ|фото|карточк)|01\b|заставк|реалистичн|ракурс|в одну сторону|направлен|атмосфер"),
    "texts": ("Тексты и УТП", r"утп|текст|описани|рич|rich|палиндром|дублир"),
    "photo_meaning": ("Фото не по смыслу подписи", r"по смыслу|оптика.*оптик|салон.*салон|колесо вместо|изображение строго"),
    "layout": ("Макет: авто не целиком, блоки, формат", r"целиком|верхн\w* 2/3|вертикальн|формат|макет"),
    "structure": ("Разная структура слайдов у комплектаций", r"структур|последовательност\w* слайд|унифицир"),
    "image_quality": ("Качество, резкость, вес изображения", r"качеств|резкост|кб\b|размыт|пиксел"),
    "excel": ("Excel выгрузки: пустые поля, вес, опции", r"excel|эксел|колонк|вес упаков|не заполн|опци|выгрузк|ссылки на фото"),
    "excel_rows": ("Карточки не совпадают со строками Excel дилера", r"строк\w* excel|построчн|сверк\w* с excel|каждая строка"),
    "color": ("Цвета перепутаны / не те названия цветов", r"цвет\w* (кузова|автомоб)|цвета.*перепута|соответствие .*цвета|не перепутан"),
    "dealer_photos": ("Живые фото дилера / фотобанк", r"живые фото|фотобанк|фото дилер"),
    "process": ("Сбой процесса (Mac, разрешения, расписание)", r"no_signed_approval|mac|мост|сбой|завис"),
    "other": ("Прочее", r""),
}
# что предлагать, когда причина повторяется
ACTIONS = {
    "style": ("checklist", "Референс/стиль из задачи перенесён на все слайды 01–08 (сравнить с файлом референса)"),
    "coverage": ("checklist", "Состав: все модели, комплектации и цвета из задачи / Excel дилера (cards_check = 0)"),
    "logo": ("checklist", "Логотип дилера файлом (светлый и тёмный варианты), титул пакета — дилер"),
    "cover": ("checklist", "Обложки: одно направление и ракурс у всех авто, реальная модель, без фото другого цвета"),
    "texts": ("checklist", "УТП и акции из задачи есть на слайдах; слайды не дублируют друг друга"),
    "photo_meaning": ("checklist", "Каждое фото на 02–04 соответствует подписи пункта (оптика → оптика, салон → салон)"),
    "layout": ("checklist", "Авто целиком в верхних 2/3, инфоблоки не заходят на авто"),
    "structure": ("checklist", "Одинаковая последовательность и расположение блоков у всех комплектаций модели"),
    "image_quality": ("checklist", "Изображения: рендер ×2, без артефактов, лимит веса соблюдён"),
    "excel": ("code", "excel_check.py --fix и excel_check = 0 перед --deliver (вес, опции, ТН ВЭД, цвета)"),
    "excel_rows": ("code", "cards_check.py = 0: каждая строка Excel дилера = карточка, цвет и артикул дословно"),
    "color": ("checklist", "Названия цветов дословно из Excel дилера / сайта бренда; цвет фото = цвет позиции"),
    "dealer_photos": ("checklist", "Живые фото дилера — только если задача разрешает"),
    "process": ("infra", "Устранить причину сбоя (локальный запуск / подпись задачи)"),
}


def now():
    return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def read(p):
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write(p, rows):
    LD.mkdir(exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def classify(text):
    t = (text or "").lower().replace("ё", "е")
    got = [k for k, (_, pat) in REASONS.items() if pat and re.search(pat, t)]
    return got or ["other"]


def cmd_add(a):
    reasons = [r.strip() for r in (a.reason or "").split(",") if r.strip()] or classify(a.note)
    bad = [r for r in reasons if r not in REASONS]
    if bad:
        sys.exit(f"неизвестные причины: {bad}; допустимые: {', '.join(REASONS)}")
    rows = read(LESSONS)
    rec = {"ts": a.ts or now(), "kind": a.kind, "order": a.order, "kaiten": a.kaiten, "dealer": a.dealer,
           "brand": a.brand, "manager": a.manager, "reasons": reasons if a.kind != "approved" else [],
           "post": a.post, "in_task": a.in_task, "rounds": a.rounds, "note": (a.note or "")[:400]}
    rows.append({k: v for k, v in rec.items() if v not in (None, "", [])})
    write(LESSONS, rows)
    print(f"урок записан: {a.kind} {', '.join(reasons) if a.kind != 'approved' else ''}".strip())


def cmd_report(a):
    rows = read(LESSONS)
    since = (dt.datetime.utcnow() - dt.timedelta(days=a.days)).isoformat()
    win = [r for r in rows if r["ts"] >= since]
    rw = [r for r in win if r["kind"] == "rework"]
    ap_ = [r for r in win if r["kind"] == "approved"]
    fl = [r for r in win if r["kind"] == "failure"]
    first = sum(1 for r in ap_ if not r.get("rounds"))
    cnt = collections.Counter(x for r in rw for x in r.get("reasons", []))
    by_mgr = collections.Counter(r.get("manager") for r in rw if r.get("manager"))
    in_task = sum(1 for r in rw if str(r.get("in_task", "")).lower() in ("yes", "да", "true"))
    props = read(PROPOSALS)
    open_reason = {p["reason"] for p in props if p["status"] in ("proposed", "approved")}
    new = []
    for reason, c in cnt.most_common():
        if c >= 2 and reason not in open_reason and reason in ACTIONS:
            kind, text = ACTIONS[reason]
            pid = f"P{len(props) + len(new) + 1:03d}"
            new.append({"id": pid, "ts": now(), "reason": reason, "count": c, "kind": kind, "action": text,
                        "status": "proposed"})
    if new:
        write(PROPOSALS, props + new)
        props += new
    # проверка эффекта одобренных
    eff = []
    for p in props:
        if p["status"] == "approved" and p.get("verify_after", "9") <= now():
            after = [r for r in rows if r["kind"] == "rework" and r["ts"] >= p["approved_at"] and p["reason"] in r.get("reasons", [])]
            before = p.get("count", 0)
            eff.append(f"{p['id']} «{REASONS[p['reason']][0]}»: до {before} за период, после внедрения {len(after)} → "
                       + ("работает" if len(after) < before else "НЕ помогло — пересмотреть"))
    d = dt.date.today().isoformat()
    L = [f"# Ретро конвейера — {d} (за {a.days} дн.)", "",
         "| Показатель | Значение |", "| --- | --- |",
         f"| Согласований | {len(ap_)}, из них с первого раза {first} ({(100 * first // len(ap_)) if ap_ else 0}%) |",
         f"| Правок менеджеров | {len(rw)}, требование было в задаче: {in_task} |",
         f"| Сбоев процесса | {len(fl)} |", "",
         "## Причины правок", *[f"- {REASONS[k][0]} — {v}" for k, v in cnt.most_common()],
         "", "## Кто правит чаще", *[f"- {k} — {v}" for k, v in by_mgr.most_common(5)], ""]
    pend = [p for p in props if p["status"] == "proposed"]
    if pend:
        L += ["## Предложения на решение CPO (learn.py decide <id> approve|reject)",
              *[f"- **{p['id']}** [{p['kind']}] повтор «{REASONS[p['reason']][0]}» ×{p['count']} → {p['action']}" for p in pend], ""]
    if eff:
        L += ["## Эффект внедрённого", *[f"- {e}" for e in eff], ""]
    text = "\n".join(L)
    out = ROOT / "Отчеты" / f"Ретро {d}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


def cmd_decide(a):
    props = read(PROPOSALS)
    p = next((x for x in props if x["id"] == a.pid), None)
    if not p:
        sys.exit("нет такого предложения")
    p["status"] = "approved" if a.decision == "approve" else "rejected"
    p["decided_at"] = now()
    if a.comment:
        p["cpo"] = a.comment
    if p["status"] == "approved":
        p["approved_at"] = now()
        p["verify_after"] = (dt.datetime.utcnow() + dt.timedelta(days=14)).replace(microsecond=0).isoformat() + "Z"
        if p["kind"] == "checklist":
            dfl = json.loads(DEFAULTS.read_text(encoding="utf-8")) if DEFAULTS.exists() else []
            if not any(x["reason"] == p["reason"] for x in dfl):
                dfl.append({"reason": p["reason"], "text": p["action"], "since": now()[:10], "from": p["id"]})
                DEFAULTS.write_text(json.dumps(dfl, ensure_ascii=False, indent=1), encoding="utf-8")
    write(PROPOSALS, props)
    print(f"{p['id']}: {p['status']}" + (" — пункт добавлен в чек-лист требований" if p["status"] == "approved" and p["kind"] == "checklist" else ""))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("add")
    for k in ("order", "kaiten", "dealer", "brand", "manager", "reason", "post", "in_task", "note", "ts"):
        s.add_argument("--" + k.replace("_", "-"), dest=k)
    s.add_argument("--kind", choices=["rework", "approved", "failure", "cpo_fix"], required=True)
    s.add_argument("--rounds", type=int)
    c = sp.add_parser("classify"); c.add_argument("text")
    r = sp.add_parser("report"); r.add_argument("--days", type=int, default=7)
    d = sp.add_parser("decide"); d.add_argument("pid"); d.add_argument("decision", choices=["approve", "reject"]); d.add_argument("comment", nargs="?")
    sp.add_parser("defaults")
    a = ap.parse_args()
    if a.cmd == "add":
        cmd_add(a)
    elif a.cmd == "classify":
        for k in classify(a.text):
            print(f"{k} — {REASONS[k][0]}")
    elif a.cmd == "report":
        cmd_report(a)
    elif a.cmd == "decide":
        cmd_decide(a)
    else:
        print(DEFAULTS.read_text(encoding="utf-8") if DEFAULTS.exists() else "[]")


if __name__ == "__main__":
    main()
