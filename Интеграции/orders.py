#!/usr/bin/env python3
"""Локальное состояние заказов (режим запуска с Мака, решение CPO 29.10.2026: Kaiten — главный интерфейс, веб-пульт не используется).
Файл: Интеграции/state/orders.json  {"<id>": {...поля заказа как на пульте...}}. Писать ТОЛЬКО через этот скрипт.

  orders.py list [--all]                 активные заказы кратко (без done; --all — все)
  orders.py get <id>                     заказ целиком
  orders.py new <id> '<json>'            создать заказ (status queued, stage 0 по умолчанию)
  orders.py set <id> '<json>'            слить поля (вложенные dict сливаются; null удаляет поле)
  orders.py progress <id> <модель> <узел> [заметка]   чекпоинт progress.models + updated
  orders.py lock <id> <сессия>           взять lock (exit 4, если чужой lock жив < 60 мин)
  orders.py heartbeat <id>               обновить heartbeat
  orders.py unlock <id>
  orders.py log "<текст>" [--order <id>] [--agent <пост>]     worklog (state/worklog.jsonl)
  orders.py event "<текст>" [--order <id>] [--level critical]  критичное для CPO (state/events.jsonl)
"""
import json, os, sys, datetime as dt, fcntl
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")
P = os.path.join(S, "orders.json")
ACTIVE = ("queued", "in_progress", "revision", "waiting_approval", "paused")

def now(): return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def age_min(ts):
    try: return (dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 60
    except Exception: return 1e9

class DB:
    def __enter__(self):
        os.makedirs(S, exist_ok=True); self.f = open(P + ".lock", "w"); fcntl.flock(self.f, fcntl.LOCK_EX)
        try: self.d = json.load(open(P, encoding="utf-8"))
        except Exception: self.d = {}
        return self
    def save(self):
        t = P + ".tmp"; json.dump(self.d, open(t, "w", encoding="utf-8"), ensure_ascii=False, indent=1); os.replace(t, P)
    def __exit__(self, *a): fcntl.flock(self.f, fcntl.LOCK_UN); self.f.close()

def merge(a, b):
    for k, v in b.items():
        if v is None: a.pop(k, None)
        elif isinstance(v, dict) and isinstance(a.get(k), dict): merge(a[k], v)
        else: a[k] = v
    return a

def lock_alive(o): return bool(o.get("lock")) and age_min(o["lock"].get("heartbeat", "")) < 60

def brief(i, o):
    return {"id": i, "status": o.get("status"), "stage": o.get("stage"), "kaiten_id": o.get("kaiten_id"), "folder": o.get("folder"),
            "lock": "жив" if lock_alive(o) else None, "updated": o.get("updated")}

def append(name, rec):
    os.makedirs(S, exist_ok=True)
    with open(os.path.join(S, name), "a", encoding="utf-8") as f: f.write(json.dumps({"ts": now(), **rec}, ensure_ascii=False) + "\n")

def opt(a, k):
    return a[a.index(k) + 1] if k in a else None

if __name__ == "__main__":
    a = sys.argv[1:]; cmd = a[0] if a else "list"; out = None; code = 0
    if cmd in ("log", "event"):
        rec = {"text": a[1], "order": opt(a, "--order")}
        if cmd == "log": rec["agent"] = opt(a, "--agent"); append("worklog.jsonl", rec)
        else: rec["level"] = opt(a, "--level") or "attention"; append("events.jsonl", rec)
        out = {"ok": True}
    else:
        with DB() as db:
            d = db.d
            if cmd == "list": out = [brief(i, o) for i, o in d.items() if "--all" in a or o.get("status") in ACTIVE]
            elif cmd == "get": out = d.get(a[1]) or {"error": "нет заказа"}
            elif cmd == "new":
                if a[1] in d: out, code = {"error": "уже есть"}, 1
                else: d[a[1]] = merge({"status": "queued", "stage": 0, "created": now(), "updated": now()}, json.loads(a[2]) if len(a) > 2 else {}); db.save(); out = brief(a[1], d[a[1]])
            elif a[1] not in d: out, code = {"error": "нет заказа"}, 1
            else:
                o = d[a[1]]
                if cmd == "set": merge(o, json.loads(a[2])); o["updated"] = now()
                elif cmd == "progress":
                    o.setdefault("progress", {}).setdefault("models", {})[a[2]] = int(a[3]) if a[3].isdigit() else a[3]
                    if len(a) > 4: o["progress"]["node"] = a[4]
                    o["updated"] = now()
                    if o.get("lock"): o["lock"]["heartbeat"] = now()
                elif cmd == "lock":
                    if lock_alive(o) and o["lock"].get("session") != a[2]: out, code = {"error": "чужой lock жив", "lock": o["lock"]}, 4
                    else: o["lock"] = {"session": a[2], "heartbeat": now()}
                elif cmd == "heartbeat":
                    if o.get("lock"): o["lock"]["heartbeat"] = now()
                elif cmd == "unlock": o["lock"] = None
                if code == 0: db.save(); out = out or brief(a[1], o)
    print(json.dumps(out, ensure_ascii=False)); sys.exit(code)
