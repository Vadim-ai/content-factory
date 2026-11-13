#!/usr/bin/env python3
"""Build a WB product-card video from approved E.Car slides (macOS AVFoundation).

Example:
  python3 "Интеграции/video_node.py" \
    --slides-dir "00 Заказы/<заказ>/02 Слайды/Светлый/<позиция>/<цвет>" \
    --out "00 Заказы/<заказ>/09 Видео/<позиция>_<цвет>.mp4"
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SWIFT_RENDERER = Path(__file__).with_name("video_node.swift")
SLIDE_SEQUENCE = (
    "01B_обложка.jpg",
    "02_почему.jpg",
    "03_характеристики.jpg",
    "04_салон.jpg",
    "08_чат.jpg",
)
MAX_WB_BYTES = 50 * 1024 * 1024


def main() -> int:
    parser = argparse.ArgumentParser(description="Видео MP4 из официальных фото и готовых слайдов WB")
    parser.add_argument("--slides-dir", required=True, help="папка слайдов одной позиции и цвета")
    parser.add_argument("--out", required=True, help="куда сохранить MP4")
    parser.add_argument("--seconds", type=int, default=20, choices=range(10, 31), metavar="10..30")
    parser.add_argument("--fps", type=int, default=25, choices=(25, 30))
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1440)
    args = parser.parse_args()

    source = Path(args.slides_dir).expanduser().resolve()
    output = Path(args.out).expanduser().resolve()
    missing = [name for name in SLIDE_SEQUENCE if not (source / name).is_file()]
    if missing:
        print(f"Нет обязательных слайдов в {source}: {', '.join(missing)}", file=sys.stderr)
        return 2
    if output.suffix.lower() != ".mp4":
        print("Выходной файл должен иметь расширение .mp4", file=sys.stderr)
        return 2
    if output.exists():
        print(f"Файл уже существует, он не перезаписан: {output}", file=sys.stderr)
        return 2
    if not shutil.which("swift"):
        print("Не найден Swift; узел рассчитан на запуск на Mac с Xcode Command Line Tools.", file=sys.stderr)
        return 2

    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "swift", str(SWIFT_RENDERER), str(output), str(args.seconds), str(args.fps),
        str(args.width), str(args.height),
        *(str(source / name) for name in SLIDE_SEQUENCE),
    ]
    result = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        if result.stdout.strip():
            print(result.stdout.strip(), file=sys.stderr)
        if result.stderr.strip():
            print(result.stderr.strip(), file=sys.stderr)
        return result.returncode

    size = output.stat().st_size
    if size > MAX_WB_BYTES:
        print(f"Видео больше лимита WB 50 МБ: {size} байт ({output})", file=sys.stderr)
        return 2
    print(f"{output}\n{args.seconds} сек · {args.width}×{args.height} · H.264 MP4 · {size // 1024} КБ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
