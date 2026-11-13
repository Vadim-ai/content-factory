#!/usr/bin/env python3
"""/support <номер заявки> — короткая справка по заказу (только чтение).
Kaiten: колонка, последние комментарии; папки заказа и согласования; файлы. Ключи не выводит."""
import sys, os, json, glob, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kaiten_sync as k
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = {k.COL_WORK: "В работе", k.COL_REVIEW: "На согласовании", k.COL_REWORK: "Доработка", k.COL_APPROVED: "Согласовано", k.COL_DONE: "Готово"}

def main(cid):
    c = k.api(f"/cards/{cid}")
    print(f"#{cid} {c.get('title','')}")
    print("Колонка:", NAMES.get(c.get("column_id"), "Очередь"), "| обновлена:", c.get("updated", "")[:16])
    try: print("Инициатор:", k.initiator(cid))
    except Exception: pass
    try:
        cm = k.api(f"/cards/{cid}/comments")
        print("Последние комментарии:")
        for x in cm[-3:]:
            who = (x.get("author") or {}).get("full_name", "?")
            print(" -", who + ":", " ".join((x.get("text") or "").split())[:220])
    except Exception as e:
        print("Комментарии недоступны:", str(e)[:80])
    key = unicodedata.normalize("NFC", (c.get("title") or "").split(" - ")[0].split()[0]).lower() if c.get("title") else ""
    for base in ("00 Заказы", "Согласование"):
        for d in sorted(glob.glob(os.path.join(ROOT, base, "*"))):
            n = unicodedata.normalize("NFC", os.path.basename(d)).lower().replace("-", " ").replace("_", " ")
            if key and key in n:
                fs = [f for f in os.listdir(d) if not f.startswith(".")]
                print(f"{base}/{os.path.basename(d)}: {len(fs)} эл.", "|", ", ".join(sorted(fs)[:6]))
if __name__ == "__main__":
    main(int(sys.argv[1]))
