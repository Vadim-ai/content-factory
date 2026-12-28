#!/usr/bin/env python3
"""White-Label мастер развёртывания Content Factory для нового отдела или компании.

Создаёт изолированный конфиг tenant.json и заготовку .env без хардкода E.Car.

Пример:
  python3 conveyor_v2/setup_tenant.py --company "AutoGroup" --kaiten-board 123456 --s3-bucket "autogroup-mp"
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TENANTS_DIR = ROOT / "conveyor_v2" / "tenants"


def slugify(name: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in name.strip())
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned.strip("_") or "tenant"


def create_tenant(
    company: str,
    domain: str,
    style: str,
    kaiten_board: int | None,
    s3_bucket: str,
    ui_port: int,
    kam_hours: float,
    design_primary: str,
    design_fallback: str,
) -> Path:
    TENANTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = slugify(company)
    cfg = {
        "tenant_id": slug,
        "company": company,
        "domain": domain,
        "marketplaces": ["ozon", "wb"],
        "design_module": {
            "style_preset": style,
            "primary_engine": design_primary,
            "fallback_engine": design_fallback,
            "format": "1086x1448",
        },
        "kaiten": {
            "board_id": kaiten_board,
            "columns": [
                "Очередь",
                "В работе",
                "Согласование цен",
                "На согласовании",
                "Доработка",
                "Согласовано",
                "Отправить на маркетплейсы",
                "Готово",
            ],
            "custom_fields": ["Фид / сайт дилера"],
        },
        "storage": {
            "s3_bucket": s3_bucket,
        },
        "orchestrator": {
            "run_mode": "hourly_or_command",
            "kam_inactive_reminder_hours": kam_hours,
            "importer_cache_ttl_days": 30,
        },
        "ui": {
            "host": "0.0.0.0",
            "port": ui_port,
        },
    }
    out_path = TENANTS_DIR / f"{slug}.json"
    out_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser(description="Развёртывание Content Factory для новой компании/отдела")
    p.add_argument("--company", required=True, help="Название компании или отдела")
    p.add_argument("--domain", default="automotive", help="Ниша (по умолчанию automotive)")
    p.add_argument("--style", default="NFS Futuristic + Синтегро 212", help="Стиль Модуля Дизайн")
    p.add_argument("--kaiten-board", type=int, default=None, help="ID доски Kaiten")
    p.add_argument("--s3-bucket", default="", help="Имя S3 бакета")
    p.add_argument("--ui-port", type=int, default=8787, help="Порт локального UI")
    p.add_argument("--kam-hours", type=float, default=24.0, help="SLA напоминания KAM (часы)")
    p.add_argument("--design-primary", default="nano_banana", help="Основной движок Модуля Дизайн")
    p.add_argument("--design-fallback", default="gpt_image_subscription", help="Резервный движок (GPT подписка)")
    args = p.parse_args()

    out = create_tenant(
        company=args.company,
        domain=args.domain,
        style=args.style,
        kaiten_board=args.kaiten_board,
        s3_bucket=args.s3_bucket,
        ui_port=args.ui_port,
        kam_hours=args.kam_hours,
        design_primary=args.design_primary,
        design_fallback=args.design_fallback,
    )
    print(json.dumps({"ok": True, "tenant_config": str(out)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
