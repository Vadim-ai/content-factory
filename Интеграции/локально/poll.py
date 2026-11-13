#!/usr/bin/env python3
"""Локальный опрос конвейера (macOS launchd, каждые 10 минут). Модель не вызывается, пока нет работы — 0 токенов.
Работа есть → запуск Claude Code на этом Маке: оркестратор (sonnet) или исполнитель доработок (opus). Один запуск за раз.
  python3 poll.py            обычный опрос
  python3 poll.py --force    принудительный запуск оркестратора («Запустить конвейер»)
  python3 poll.py --dry      показать решение, ничего не запускать"""
import json, os, sys, subprocess, hashlib, datetime as dt, time
HERE = os.path.dirname(os.path.abspath(__file__)); INT = os.path.dirname(HERE); ROOT = os.path.dirname(INT)
STATE = os.path.join(INT, "state"); LOGS = os.path.join(STATE, "logs"); os.makedirs(LOGS, exist_ok=True)
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
sys.path.insert(0, INT); import daily_limit
PST = os.path.join(STATE, "poll.json"); RUNLOCK = os.path.join(STATE, "runner.pid")

def now(): return dt.datetime.now(dt.timezone.utc)
def iso(t=None): return (t or now()).strftime("%Y-%m-%dT%H:%M:%SZ")
def mins_since(ts):
    try: return (now() - dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 60
    except Exception: return 1e9
def log(msg):
    with open(os.path.join(LOGS, "poll.log"), "a", encoding="utf-8") as f: f.write(f"{iso()} {msg}\n")
def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d
def save(p, v):
    t = p + ".tmp"; json.dump(v, open(t, "w", encoding="utf-8"), ensure_ascii=False, indent=1); os.replace(t, p)
def h(s): return hashlib.sha1((s or "").encode()).hexdigest()[:10]

def runner_alive():
    try: pid = int(open(RUNLOCK).read().strip()); os.kill(pid, 0); return True
    except Exception: return False

def run_claude(kind, note):
    prompt = open(os.path.join(HERE, f"prompt_{kind}.md"), encoding="utf-8").read() + (f"\n\nПричина запуска: {note}" if note else "")
    cmd = [CFG["claude"], "-p", prompt, "--model", CFG[f"model_{kind}"], "--output-format", "json", "--max-turns", str(CFG.get("max_turns", 200)),
           "--permission-mode", "acceptEdits", "--allowedTools", "Bash,Read,Write,Edit,Glob,Grep,WebSearch,WebFetch"]
    stamp = now().strftime("%Y%m%d_%H%M%S"); out = os.path.join(LOGS, f"{stamp}_{kind}.json")
    open(RUNLOCK, "w").write(str(os.getpid())); t0 = time.time(); rc = None
    try:
        with open(out, "w", encoding="utf-8") as f:
            p = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, timeout=CFG.get("timeout_min", 120) * 60); rc = p.returncode
    except subprocess.TimeoutExpired: rc = "timeout"
    finally:
        try: os.remove(RUNLOCK)
        except Exception: pass
    r = load(out, {}); rec = {"ts": iso(), "kind": kind, "note": note, "rc": rc, "sec": round(time.time() - t0),
           "cost_usd": r.get("total_cost_usd"), "turns": r.get("num_turns"), "usage": r.get("usage"), "result": (r.get("result") or "")[:400], "log": os.path.basename(out)}
    with open(os.path.join(STATE, "runs.jsonl"), "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"{kind} done rc={rc} sec={rec['sec']} cost={rec['cost_usd']}"); return rec

def kaiten():
    p = subprocess.run([sys.executable, os.path.join(INT, "kaiten_sync.py")], cwd=ROOT, capture_output=True, text=True, timeout=300)
    return json.loads(p.stdout)

def decide(ks, orders, st, force):
    q = daily_limit.status(); act = {i: o for i, o in orders.items() if o.get("status") not in ("done",)}
    alive = lambda o: bool(o.get("lock")) and mins_since(o["lock"].get("heartbeat") or o["lock"].get("at") or "") < 60
    by_k = {o.get("kaiten_id"): o for o in orders.values()}
    rev = [i for i, o in act.items() if o.get("status") == "revision" and not alive(o)]
    rework_new = [x["kaiten_id"] for x in ks.get("rework", []) if (by_k.get(x["kaiten_id"]) or {}).get("status") != "revision"]
    missing = [x["kaiten_id"] for x in ks.get("in_work", []) if x["kaiten_id"] not in by_k]
    kw = {"new": [x.get("kaiten_id") for x in ks.get("new", [])], "approved": [x["kaiten_id"] for x in ks.get("approved", [])],
          "rework": rework_new, "replies": [x["kaiten_id"] for x in ks.get("replies", [])], "support": [x["kaiten_id"] for x in ks.get("support", [])], "publish": [x["kaiten_id"] for x in ks.get("publish", [])], "in_work_missing": missing}
    fp = h(json.dumps({**kw, "notes": sorted(h(x.get("note")) for k in ("rework", "replies") for x in ks.get(k, []))}, sort_keys=True))
    has_kw = any(kw.values())
    cont = [i for i, o in act.items() if (o.get("status") == "in_progress" and not alive(o)) or (o.get("status") == "queued" and q["left"] > 0)]
    since = mins_since(st.get("orchestrator_end", ""))
    if rev: return "revise", f"доработки: {', '.join(rev)}", fp
    if force: return "orchestrator", "принудительный запуск", fp
    if has_kw and (fp != st.get("fp") or since > 60): return "orchestrator", "Kaiten: " + json.dumps({k: v for k, v in kw.items() if v}, ensure_ascii=False), fp
    if cont and since > 50: return "orchestrator", f"продолжить: {', '.join(cont)}", fp
    return None, "без изменений", fp

if __name__ == "__main__":
    force, dry = "--force" in sys.argv, "--dry" in sys.argv
    if not os.path.exists(os.path.join(STATE, "local_enabled")) and not dry:  # переключение с облака делает CPO/Claude: пауза облачных задач + свежий orders.json
        log("ждёт переключения с облака (нет state/local_enabled)"); sys.exit(0)
    if runner_alive(): log("занято: Claude уже работает"); sys.exit(0)
    try: ks = kaiten()
    except Exception as e: log(f"kaiten_sync ошибка: {e}"); sys.exit(1)
    orders = load(os.path.join(STATE, "orders.json"), {}); st = load(PST, {})
    kind, note, fp = decide(ks, orders, st, force)
    if dry: print(json.dumps({"run": kind, "note": note}, ensure_ascii=False)); sys.exit(0)
    st["last_poll"] = iso()
    if not kind: save(PST, st); log("без изменений"); sys.exit(0)
    log(f"запуск {kind}: {note}")
    st["fp"] = fp; st[f"{kind}_start"] = iso(); save(PST, st)
    rec = run_claude(kind, note)
    st = load(PST, {}); st[f"{kind}_end"] = iso(); save(PST, st)
    if kind == "revise":  # после доработок — один оркестратор, если что-то ещё ждёт
        orders = load(os.path.join(STATE, "orders.json"), {}); k2, n2, fp2 = decide(kaiten(), orders, st, False)
        if k2 == "orchestrator": st["fp"] = fp2; save(PST, st); run_claude("orchestrator", n2); st = load(PST, {}); st["orchestrator_end"] = iso(); save(PST, st)
