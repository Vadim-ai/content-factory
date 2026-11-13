#!/bin/zsh
# Принудительный запуск конвейера (аналог кнопки пульта). Работает в фоне, окно Терминала можно закрыть.
HERE="$(cd "$(dirname "$0")" && pwd)"; INT="$(dirname "$HERE")"; ROOT="$(dirname "$INT")"
PY="$(/usr/bin/python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("python","/usr/bin/python3"))' "$HERE/config.json")"
cd "$ROOT" && nohup "$PY" "Интеграции/локально/poll.py" --force >> "$INT/state/logs/launchd.log" 2>&1 &
echo "Запущено. Ход работы: zsh \"$HERE/status.sh\""
