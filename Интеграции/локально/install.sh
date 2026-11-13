#!/bin/zsh
# Установка локального запуска конвейера E.Car на этом Маке. Запуск: zsh "<папка>/Интеграции/локально/install.sh"
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; INT="$(dirname "$HERE")"; ROOT="$(dirname "$INT")"
LABEL="kz.ecar.conveyor"; PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"; LOGS="$INT/state/logs"; mkdir -p "$LOGS"
say() { print -P "%B$1%b"; }

say "1/6 Python"
PY=""; for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do [ -x "$p" ] && { PY="$p"; break; }; done
[ -z "$PY" ] && { echo "Нет python3. Выполните: xcode-select --install  и запустите install.sh снова."; exit 1; }
"$PY" -c 'import sys; assert sys.version_info >= (3, 9)' || { echo "Нужен Python 3.9+ ($PY)"; exit 1; }
echo "  $PY ($("$PY" -V))"

say "2/6 Библиотеки (Pillow, openpyxl, playwright)"
"$PY" -m pip install --user -q --break-system-packages Pillow openpyxl playwright 2>/dev/null || "$PY" -m pip install --user -q Pillow openpyxl playwright || { echo "pip не сработал"; exit 1; }

say "3/6 Браузер для слайдов (Chromium, ~200 МБ, один раз)"
PLAYWRIGHT_BROWSERS_PATH="$INT/браузер/browsers-mac" "$PY" -m playwright install chromium || { echo "Chromium не установился"; exit 1; }

say "4/6 Claude Code"
CL="$(command -v claude 2>/dev/null)"; for p in "$HOME/.local/bin/claude" "$HOME/.claude/local/claude" /opt/homebrew/bin/claude /usr/local/bin/claude; do [ -z "$CL" ] && [ -x "$p" ] && CL="$p"; done
if [ -z "$CL" ]; then
  echo "Claude Code не найден. Установите:  curl -fsSL https://claude.ai/install.sh | bash"
  echo "Затем выполните  claude  , войдите своим аккаунтом Claude, выйдите (/exit) и запустите install.sh снова."; exit 1
fi
echo "  $CL ($("$CL" --version 2>/dev/null))"
T="$(cd "$ROOT" && "$CL" -p "Ответь одним словом: готово" --model sonnet --output-format json 2>&1)"
echo "$T" | "$PY" -c 'import sys,json; d=json.load(sys.stdin); sys.exit(1 if d.get("is_error") else 0)' 2>/dev/null \
  || { echo "Claude Code не отвечает (нужен вход?). Выполните  claude  , войдите, затем снова install.sh."; echo "$T" | head -5; exit 1; }
echo "  вход в Claude — ок"
"$PY" - "$HERE/config.json" "$CL" "$PY" <<'PYEOF'
import json, sys
p, cl, py = sys.argv[1:4]; c = json.load(open(p)); c["claude"] = cl; c["python"] = py; json.dump(c, open(p, "w"), indent=1)
PYEOF

say "5/6 Расписание (launchd: опрос каждые 10 минут, без токенов, пока нет работы)"
cat > "$PLIST" <<PLEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>Label</key><string>$LABEL</string>
 <key>ProgramArguments</key><array><string>/bin/zsh</string><string>-lc</string><string>cd '$ROOT' &amp;&amp; '$PY' 'Интеграции/локально/poll.py'</string></array>
 <key>StartInterval</key><integer>600</integer>
 <key>RunAtLoad</key><true/>
 <key>StandardOutPath</key><string>$LOGS/launchd.log</string>
 <key>StandardErrorPath</key><string>$LOGS/launchd.log</string>
</dict></plist>
PLEOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null; launchctl bootstrap "gui/$(id -u)" "$PLIST" && echo "  расписание включено"

say "6/6 Проверка доступа к папке на Рабочем столе"
sleep 20
if grep -q "Operation not permitted" "$LOGS/launchd.log" 2>/dev/null; then
  echo "macOS не пускает фоновый запуск в папку на Рабочем столе. Откройте: Системные настройки → Конфиденциальность и безопасность → Полный доступ к диску → «+» → Cmd+Shift+G → /bin/zsh → Открыть, включите переключатель. Затем: launchctl kickstart -k gui/$(id -u)/$LABEL"
else
  tail -3 "$LOGS/poll.log" 2>/dev/null || echo "  лог опроса появится через минуту: $LOGS/poll.log"
fi
echo; say "Готово. Не давайте Маку засыпать от сети: Системные настройки → Аккумулятор/Питание → «Не переходить в режим сна автоматически, когда дисплей выключен»."
echo "Статус: zsh \"$HERE/status.sh\"   Запустить сейчас: zsh \"$HERE/run_now.sh\"   Выключить: zsh \"$HERE/uninstall.sh\""
