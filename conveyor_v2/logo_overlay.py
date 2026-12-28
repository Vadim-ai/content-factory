#!/usr/bin/env python3
"""Пост-проход Модуля Дизайн v2.2: точное наложение оригинальных логотипов дилера и бренда поверх AI-сцены.
Гарантирует 100% бритвенную чёткость логотипов в безопасной зоне Ozon/WB без замыливания нейросетью.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from PIL import Image


def composite_logos(
    slide_path: Path,
    out_path: Path,
    dealer_logo: Path | None = None,
    brand_logo: Path | None = None,
    top_margin: int = 58,
    dealer_h: int = 56,
    brand_h: int = 28,
    gap: int = 14,
) -> Path:
    base = Image.open(slide_path).convert("RGBA")
    w, _ = base.size
    y = top_margin

    for logo_path, target_h in ((dealer_logo, dealer_h), (brand_logo, brand_h)):
        if not logo_path or not logo_path.exists():
            continue
        im = Image.open(logo_path).convert("RGBA")
        ratio = target_h / im.height
        new_w = max(1, int(round(im.width * ratio)))
        im = im.resize((new_w, target_h), Image.LANCZOS)
        x = (w - new_w) // 2
        base.alpha_composite(im, (x, y))
        y += target_h + gap

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path, "JPEG", quality=94)
    return out_path


def main() -> None:
    p = argparse.ArgumentParser(description="Наложение оригинальных логотипов поверх AI-слайда (Safe Zone)")
    p.add_argument("slide", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--dealer-logo", type=Path)
    p.add_argument("--brand-logo", type=Path)
    p.add_argument("--top-margin", type=int, default=58)
    args = p.parse_args()
    out = composite_logos(args.slide, args.output, args.dealer_logo, args.brand_logo, args.top_margin)
    print(f"OK: {out}")


if __name__ == "__main__":
    main()
