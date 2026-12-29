#!/usr/bin/env python3
"""Собирает нативное macOS-приложение «E.Car Пульт.app» (в корне проекта или в /Applications).

Запуск:
  python3 conveyor_v2/macos/build_mac_app.py
  python3 conveyor_v2/macos/build_mac_app.py --install-applications
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent.parent
APP_NAME = "E.Car Пульт.app"


def make_icon_icns(dst_icns: Path) -> None:
    """Генерирует фирменную macOS иконку (тёмно-синий градиент + оранжевый акцент E.Car)."""
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Скруглённый квадрат macOS squircle-style
    pad = 64
    draw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=210, fill=(11, 25, 54, 255))
    # Внутренняя неоновая рамка
    draw.rounded_rectangle(
        [pad + 24, pad + 24, size - pad - 24, size - pad - 24],
        radius=188,
        outline=(59, 130, 246, 180),
        width=10,
    )
    # Оранжевый акцентный блок-индикатор конвейера (3 узла + стрелка)
    draw.rounded_rectangle([190, 260, 834, 410], radius=48, fill=(255, 122, 0, 255))
    draw.rounded_rectangle([190, 455, 620, 585], radius=40, fill=(30, 58, 118, 255))
    draw.rounded_rectangle([655, 455, 834, 585], radius=40, fill=(34, 197, 94, 255))
    draw.rounded_rectangle([190, 630, 834, 760], radius=40, fill=(22, 44, 92, 255))
    # Точки узлов внутри нижней панели
    for cx in (280, 420, 560, 700):
        draw.ellipse([cx - 26, 669, cx + 26, 721], fill=(147, 197, 253, 255))

    img.save(dst_icns, format="ICNS", sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)])


def build_app(target_dir: Path, port: int = 8787) -> Path:
    app_path = target_dir / APP_NAME
    if app_path.exists():
        shutil.rmtree(app_path)

    contents = app_path / "Contents"
    macos_dir = contents / "MacOS"
    res_dir = contents / "Resources"
    macos_dir.mkdir(parents=True, exist_ok=True)
    res_dir.mkdir(parents=True, exist_ok=True)

    # Info.plist
    info_plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>E.Car Пульт</string>
  <key>CFBundleDisplayName</key>
  <string>E.Car Пульт</string>
  <key>CFBundleIdentifier</key>
  <string>agency.ecar.conveyor.pult</string>
  <key>CFBundleVersion</key>
  <string>2.2</string>
  <key>CFBundleShortVersionString</key>
  <string>2.2</string>
  <key>CFBundleExecutable</key>
  <string>launch</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
</dict>
</plist>
"""
    (contents / "Info.plist").write_text(info_plist, encoding="utf-8")

    # Иконка
    make_icon_icns(res_dir / "AppIcon.icns")

    # Лаунчер: поднимает локальный UI-сервер (если не запущен) и открывает его в режиме отдельного окна
    launcher = f"""#!/usr/bin/env bash
set -euo pipefail
PROJECT_ROOT="{ROOT}"
PORT="{port}"
URL="http://127.0.0.1:$PORT"
LOG_DIR="$PROJECT_ROOT/Интеграции/state"
mkdir -p "$LOG_DIR"

# Найти python3 (учитывая Homebrew и Framework Python на macOS)
PYTHON_BIN="$(command -v python3 || true)"
for cand in /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -x "$cand" ]; then
    PYTHON_BIN="$cand"
    break
  fi
done

# Поднять сервер, если порт ещё не занят
if ! curl -sf "$URL/api/health" >/dev/null 2>&1; then
  cd "$PROJECT_ROOT"
  nohup "$PYTHON_BIN" "$PROJECT_ROOT/conveyor_v2/ui/server.py" --host 0.0.0.0 --port "$PORT" >"$LOG_DIR/ui_server.log" 2>&1 &
  echo $! > "$LOG_DIR/ui_server.pid"
  for _ in $(seq 1 25); do
    if curl -sf "$URL/api/health" >/dev/null 2>&1; then
      break
    fi
    sleep 0.2
  done
fi

# Открыть в режиме отдельного desktop-окна (Chrome/Edge/Brave --app), иначе в Safari/браузере по умолчанию
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BRAVE="/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
EDGE="/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"

if [ -x "$CHROME" ]; then
  "$CHROME" --app="$URL" --window-size=1360,860 >/dev/null 2>&1 &
elif [ -x "$BRAVE" ]; then
  "$BRAVE" --app="$URL" --window-size=1360,860 >/dev/null 2>&1 &
elif [ -x "$EDGE" ]; then
  "$EDGE" --app="$URL" --window-size=1360,860 >/dev/null 2>&1 &
else
  open "$URL"
fi
"""
    launch_file = macos_dir / "launch"
    launch_file.write_text(launcher, encoding="utf-8")
    launch_file.chmod(launch_file.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return app_path


def main() -> None:
    p = argparse.ArgumentParser(description="Сборка macOS-приложения E.Car Пульт.app")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--out-dir", type=Path, default=ROOT, help="Куда положить .app (по умолчанию корень проекта)")
    args = p.parse_args()
    app = build_app(args.out_dir, port=args.port)
    print(f"APP_READY: {app}")


if __name__ == "__main__":
    main()
