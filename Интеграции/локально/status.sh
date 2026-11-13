#!/bin/zsh
HERE="$(cd "$(dirname "$0")" && pwd)"; INT="$(dirname "$HERE")"
echo "== Опрос (последние 5)"; tail -5 "$INT/state/logs/poll.log" 2>/dev/null
echo "== Запуски Claude (последние 5)"; tail -5 "$INT/state/runs.jsonl" 2>/dev/null | /usr/bin/python3 -c '
import sys,json
for l in sys.stdin:
  r=json.loads(l); print(r["ts"], r["kind"], "rc=", r["rc"], str(r["sec"]) + "с", "$", r.get("cost_usd"), "|", (r.get("result") or "")[:160].replace("\n", " "))'
echo "== Заказы"; /usr/bin/python3 "$INT/orders.py" list | /usr/bin/python3 -c 'import sys,json;[print(o["id"],o["status"],"stage",o["stage"],"lock" if o["lock"] else "") for o in json.load(sys.stdin)]'
echo "== Дневной лимит"; /usr/bin/python3 "$INT/daily_limit.py"
