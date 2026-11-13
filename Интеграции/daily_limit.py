#!/usr/bin/env python3
"""Дневной лимит конвейера (решение CPO 28.10.2026): не более 3 НОВЫХ заказов в производство за календарный день (Алматы, UTC+5).
Считается только старт производства заказа (queued → in_progress: автостарт или new_order). Не считаются: приём задачи и вопросы
инициатору, продолжение уже начатого заказа на следующий день, доработки (revise), согласование и выдача Excel.

  python3 "Интеграции/daily_limit.py"                 → {"date","limit","used","left","today"}
  python3 "Интеграции/daily_limit.py" --take <id>      → старт разрешён (exit 0) или лимит исчерпан (exit 3, "next" — дата старта)
                                                          повторный --take того же заказа (в любой день) → ok, лимит не тратит
  python3 "Интеграции/daily_limit.py" --notify <id>    → {"first": true} один раз в день на заказ — тогда писать комментарий в Kaiten
Лимит меняется полем "limit" в state/daily_limit.json."""
import json, os, sys, datetime as dt
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "daily_limit.json")
TZ = dt.timezone(dt.timedelta(hours=5))

def load():
    try: return json.load(open(P, encoding="utf-8"))
    except Exception: return {"limit": 3, "starts": {}, "notified": {}}

def save(s):
    os.makedirs(os.path.dirname(P), exist_ok=True); t = P + ".tmp"
    json.dump(s, open(t, "w", encoding="utf-8"), ensure_ascii=False, indent=1); os.replace(t, P)

def today(): return dt.datetime.now(TZ).date().isoformat()

def status(s=None):
    s = s or load(); d = today(); used = s["starts"].get(d, [])
    lim = 9999 if d <= s.get("unlimited_until", "") else s.get("limit_dates", {}).get(d, s["limit"])  # без лимита до даты unlimited_until включительно (CPO 30.10: лимит с понедельника 02.11)
    return {"date": d, "limit": lim, "used": len(used), "left": max(0, lim - len(used)), "today": used}

def take(oid):
    s = load(); d = today()
    for day, ids in s["starts"].items():
        if oid in ids: return {"ok": True, "already": day, **status(s)}, 0
    st = status(s)
    if st["left"] <= 0:
        nxt = (dt.datetime.now(TZ).date() + dt.timedelta(days=1)).isoformat()
        return {"ok": False, "next": nxt, **st}, 3
    s["starts"].setdefault(d, []).append(oid); save(s); return {"ok": True, **status(s)}, 0

def notify(oid):
    s = load(); d = today()
    if s["notified"].get(oid) == d: return {"first": False}
    s["notified"][oid] = d; save(s); return {"first": True}

if __name__ == "__main__":
    a = sys.argv; code = 0
    if "--take" in a: r, code = take(a[a.index("--take") + 1])
    elif "--notify" in a: r = notify(a[a.index("--notify") + 1])
    else: r = status()
    print(json.dumps(r, ensure_ascii=False)); sys.exit(code)
