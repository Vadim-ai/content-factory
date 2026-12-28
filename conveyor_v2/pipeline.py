#!/usr/bin/env python3
"""E.Car Conveyor v2 — архитектура узлов 0–11, контролёры, кэш импортера, парсер фидов и SLA-контроль KAM.

Использование:
  python3 conveyor_v2/pipeline.py --graph               # вывести граф узлов v2
  python3 conveyor_v2/pipeline.py --cache <БРЕНД>       # проверить кэш сайта импортера
  python3 conveyor_v2/pipeline.py --feed <путь>         # разобрать таблицу/фид (XML/YML/CSV/JSON)
  python3 conveyor_v2/pipeline.py --orchestrator-check  # проверка простоя узлов и неактивности KAM (dry-run)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "Интеграции" / "state"
BRANDS_DIR = ROOT / "Интеграции" / "brands"
ORDERS_FILE = STATE_DIR / "orders.json"

# Новая цепочка конвейера v2 (узел 4 «синтетический A/B» удалён, 5 и 6 объединены)
NODES: list[dict[str, Any]] = [
    {
        "id": "0",
        "code": "intake",
        "name": "Приём заказа (Intake)",
        "kind": "production",
        "legacy_posts": ["0"],
        "description": "Забор задачи из Kaiten, проверка таблицы/фида, профиля дилера и чек-листа требований.",
        "checklist": [],
    },
    {
        "id": "1",
        "code": "seo_catalog",
        "name": "SEO, таблица/фид и кэш импортера",
        "kind": "production",
        "legacy_posts": ["1"],
        "description": "Разбор позиций из таблицы или фида. Если данные с сайта импортера уже в кэше — переиспользуем и сразу идём на сайт дилера.",
        "checklist": [],
    },
    {
        "id": "2",
        "code": "data_collector",
        "name": "Сборщик данных и медиа-пакета (импортер → дилер)",
        "kind": "production",
        "legacy_posts": ["1"],
        "description": "Собирает точные ТТХ и фото строго в цвете позиции с сайта импортера (при промахе кэша), затем идёт на сайт дилера за УТП и логотипами; формирует медиа-пакет для нейросети.",
        "checklist": [],
    },
    {
        "id": "2.1",
        "code": "qc_data",
        "name": "Контролёр данных и исходников",
        "kind": "controller",
        "rollback_to": "2",
        "legacy_posts": ["1"],
        "description": "Жёсткий гейт перед AI-генерацией: полнота позиций, точные ТТХ, строгий цвет фото, разрешение, лого и УТП.",
        "checklist": [
            "Все позиции из таблицы/фида дилера сопоставлены без потерь",
            "ТТХ точные на уровне модификации (0 диапазонов, lint_specs = 0)",
            "Все фото в медиа-пакете соответствуют цвету конкретной позиции (подмена цвета запрещена, >= 1200px)",
            "Логотип дилера файлом (светлый/тёмный) и УТП взяты с сайта дилера",
            "Смежные бренды (например, TENET и TENET PLUS) не смешаны",
        ],
    },
    {
        "id": "3",
        "code": "design_module",
        "name": "Модуль Дизайн (AI-композитор слайдов)",
        "kind": "production",
        "legacy_posts": ["2"],
        "description": "Выделенный нейросетевой Модуль Дизайн (Nano Banana / GPT Image): строит единую сцену 1086×1448 с верной перспективой, масштабом авто к фону, посадкой колёс с контактной тенью и вёрсткой текста по стандарту Синтегро 212.",
        "checklist": [],
    },
    {
        "id": "3.1",
        "code": "qc_visual",
        "name": "Контролёр Модуля Дизайн",
        "kind": "controller",
        "rollback_to": "3",
        "legacy_posts": ["2", "3"],
        "description": "Мультимодальная дизайн-приёмка: физика сцены (колёса на плоскости, масштаб к фону), точность авто/цвета и кириллица.",
        "checklist": [
            "В серии не менее 8 слайдов (01–08+)",
            "Уникальность ракурсов и кадров: ни один ракурс авто и ни одно фото не повторяются на разных слайдах",
            "Авто не «летает»: колёса твёрдо стоят на опорной плоскости с естественной контактной тенью",
            "Масштаб автомобиля и линия горизонта коррелируют с фоном/сценой; высокий контраст, включённая LED-оптика и контровая подсветка (эталон Hero NFS)",
            "Лёгкие геометрические шрифты, тонкие HUD-иконки, нет опечаток и наложения текста на авто",
            "Кузов, детали и цвет автомобиля точно соответствуют исходнику (нет галлюцинаций)",
            "Логотипы дилера и бренда чёткие и не искажены; нет цен, телефонов, QR и слов «лучший/№1/самый»",
        ],
    },
    {
        "id": "5-6",
        "code": "copy_and_rich",
        "name": "Копирайтер + Описание и рич-контент",
        "kind": "production",
        "legacy_posts": ["5", "6"],
        "description": "Единый текстовый узел: тексты для слайдов, заголовки, объявления, описания Ozon/WB и рич-контент.",
        "checklist": [],
    },
    {
        "id": "6.1",
        "code": "qc_text",
        "name": "Контролёр текста",
        "kind": "controller",
        "rollback_to": "5-6",
        "legacy_posts": ["5", "6", "7"],
        "description": "Формальные запреты (lint_specs --forbidden) и фактчекинг по паспорту комплектации.",
        "checklist": [
            "lint_specs.py = 0 (нет диапазонов и формулировок «на выбор»)",
            "lint_specs.py --forbidden = 0 (нет цен, телефонов, ссылок, превосходной степени)",
            "Все УТП и опции подтверждены паспортом конкретной комплектации",
            "Длины текстов укладываются в лимиты Ozon (6000) и WB (5000)",
        ],
    },
    {
        "id": "7",
        "code": "pricing",
        "name": "Менеджер по ценам",
        "kind": "production",
        "legacy_posts": ["8"],
        "description": "Расчёт и сверка цен из таблицы дилера, фида или репрайсера; отправка в столбец Kaiten «Согласование цен».",
        "checklist": [],
    },
    {
        "id": "7.1",
        "code": "qc_pricing",
        "name": "Контролёр цен и согласования",
        "kind": "controller",
        "rollback_to": "7",
        "legacy_posts": ["8"],
        "description": "Проверка стоп-правил ценообразования и факта согласования цен с KAM в Kaiten.",
        "checklist": [
            "Источник цены подтверждён (таблица дилера / фид / репрайсер)",
            "Точное совпадение модификации (подмена запрещена)",
            "Цена не ниже минимальной, отклонение <= 20% или помечено для KAM",
            "Цены подтверждены KAM в столбце Kaiten «Согласование цен»",
            "Цены отсутствуют на слайдах и в описаниях",
        ],
    },
    {
        "id": "8",
        "code": "package_builder",
        "name": "Сборщик пакета",
        "kind": "production",
        "legacy_posts": ["9"],
        "description": "Сборка PDF-пакета на согласование: титул дилера, состав заказа, выборка карточек, сводка цен.",
        "checklist": [],
    },
    {
        "id": "9",
        "code": "qc_package",
        "name": "Контролёр пакета",
        "kind": "controller",
        "rollback_to": "8",
        "legacy_posts": ["9"],
        "description": "Финальная приёмка перед отправкой KAM в Kaiten.",
        "checklist": [
            "Все контрольные точки (2.1, 3.1, 6.1, 7.1) закрыты со статусом PASS",
            "requirements.py check = 0 открытых требований",
            "Сверены последние комментарии в карточке Kaiten",
            "В пакете есть титул дилера, состав заказа и аннотация выборки",
        ],
    },
    {
        "id": "10",
        "code": "excel_builder",
        "name": "Сборщик Excel и выгрузка (Ozon/WB)",
        "kind": "production",
        "legacy_posts": ["10"],
        "description": "Загрузка фото в S3, генерация Excel для Ozon/WB, excel_check --fix = 0 и публикация по API.",
        "checklist": [],
    },
    {
        "id": "11",
        "code": "orchestrator",
        "name": "Оркестратор (SLA и рекурсия)",
        "kind": "orchestrator",
        "legacy_posts": ["process", "orch"],
        "description": "Управляет узлами без простоя, контролирует SLA, напоминает KAM при неактивности, ведёт рекурсию обучения.",
        "checklist": [],
    },
]

KAITEN_COLUMNS_V2 = {
    "queue": {"id": 6784788, "title": "Очередь"},
    "work": {"id": 6784789, "title": "В работе"},
    "price_approval": {"id": 6990633, "title": "Согласование цен"},
    "review": {"id": 6784790, "title": "На согласовании"},
    "rework": {"id": 6784791, "title": "Доработка"},
    "approved": {"id": 6784792, "title": "Согласовано"},
    "publish": {"id": 6847088, "title": "Отправить на маркетплейсы"},
    "done": {"id": 6784793, "title": "Готово"},
}
KAITEN_CUSTOM_FIELDS_V2 = {
    "feed_or_site": {"id": 700518, "key": "id_700518", "name": "Фид / сайт дилера", "type": "string"},
}


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_iso(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def check_importer_cache(brand: str, model: str | None = None, ttl_days: int = 30) -> dict[str, Any]:
    """Проверяет, есть ли актуальные данные с сайта импортера в локальном кэше (brand_base).
    Если cache_hit=True, узел 2 пропускает парсинг сайта импортера и сразу идёт на сайт дилера.
    """
    slug = brand.strip().lower().replace(" ", "_")
    candidates = [
        BRANDS_DIR / f"{slug}.json",
        BRANDS_DIR / f"{brand.strip().upper()}.json",
    ]
    found_path = next((p for p in candidates if p.exists()), None)
    if not found_path and BRANDS_DIR.exists():
        for p in BRANDS_DIR.glob("*.json"):
            if p.stem.lower() == slug:
                found_path = p
                break

    if not found_path:
        return {
            "brand": brand,
            "model": model,
            "cache_hit": False,
            "next_action": "scrape_importer_then_dealer",
            "reason": "brand_base_not_found",
        }

    mtime = dt.datetime.fromtimestamp(found_path.stat().st_mtime, tz=dt.timezone.utc)
    age_days = (utc_now() - mtime).total_seconds() / 86400.0
    data = json.loads(found_path.read_text(encoding="utf-8"))
    models_map = data.get("models") if isinstance(data, dict) else None
    has_model = True
    if model and isinstance(models_map, dict):
        has_model = any(model.lower() in k.lower() for k in models_map.keys())

    fresh = age_days <= ttl_days and has_model
    return {
        "brand": brand,
        "model": model,
        "cache_hit": fresh,
        "age_days": round(age_days, 1),
        "ttl_days": ttl_days,
        "source_file": str(found_path.relative_to(ROOT)),
        "next_action": "go_straight_to_dealer_site" if fresh else "scrape_importer_then_dealer",
    }


def parse_feed_or_table(path: str | Path) -> dict[str, Any]:
    """Универсальный разбор входного файла позиций дилера: XML/YML фид, CSV, JSON или ссылка на Excel."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"Файл не найден: {p}", "items": []}

    ext = p.suffix.lower()
    items: list[dict[str, Any]] = []

    if ext in (".xml", ".yml"):
        tree = ET.parse(p)
        root = tree.getroot()
        offers = root.findall(".//offer") or root.findall(".//car") or root.findall(".//vehicle") or list(root)
        for el in offers:
            row: dict[str, Any] = dict(el.attrib)
            for child in el:
                tag = child.tag.split("}")[-1]
                if tag == "param" and child.attrib.get("name"):
                    row[child.attrib["name"]] = (child.text or "").strip()
                elif child.text and child.text.strip():
                    row[tag] = child.text.strip()
            if row:
                items.append(row)
        return {"ok": True, "format": "xml_feed", "count": len(items), "items": items}

    if ext == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            sample = f.read(2048)
            f.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample else csv.excel
            reader = csv.DictReader(f, dialect=dialect)
            items = [dict(r) for r in reader if any((v or "").strip() for v in r.values())]
        return {"ok": True, "format": "csv_feed", "count": len(items), "items": items}

    if ext == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        items = raw if isinstance(raw, list) else raw.get("items") or raw.get("offers") or raw.get("skus") or []
        return {"ok": True, "format": "json_feed", "count": len(items), "items": items}

    if ext in (".xlsx", ".xls"):
        return {
            "ok": True,
            "format": "excel",
            "note": "Используйте Интеграции/kaiten_sync.py:read_stock для разбора Excel дилера",
            "path": str(p),
        }

    return {"ok": False, "error": f"Неподдерживаемый формат: {ext}", "items": []}


def orchestrator_check(kam_inactive_hours: float = 24.0) -> dict[str, Any]:
    """Узел 11 (Оркестратор): выявляет простаивающие заказы и задачи без активности KAM (dry-run)."""
    if not ORDERS_FILE.exists():
        return {"idle_orders": [], "kam_reminders": [], "active_count": 0}

    orders = json.loads(ORDERS_FILE.read_text(encoding="utf-8"))
    now = utc_now()
    idle_orders = []
    kam_reminders = []
    active_statuses = {"queued", "in_progress", "revision", "waiting_approval", "price_approval"}
    kam_wait_statuses = {"waiting_approval", "price_approval"}

    for oid, o in orders.items():
        status = o.get("status", "unknown")
        if status not in active_statuses:
            continue

        updated_dt = parse_iso(o.get("updated") or o.get("created"))
        age_hours = round((now - updated_dt).total_seconds() / 3600.0, 1) if updated_dt else None

        lock = o.get("lock")
        lock_hb = parse_iso(lock.get("heartbeat")) if isinstance(lock, dict) else None
        lock_alive = bool(lock_hb and (now - lock_hb).total_seconds() < 3600)

        if status in {"queued", "in_progress", "revision"} and not lock_alive:
            idle_orders.append(
                {
                    "id": oid,
                    "dealer": o.get("dealer"),
                    "brand": o.get("brand"),
                    "status": status,
                    "stage": o.get("stage"),
                    "kaiten_id": o.get("kaiten_id"),
                    "idle_hours": age_hours,
                    "action": "resume_or_dispatch",
                }
            )

        if status in kam_wait_statuses and age_hours is not None and age_hours >= kam_inactive_hours:
            wait_label = "согласования цен" if status == "price_approval" else "согласования пакета"
            kam_reminders.append(
                {
                    "id": oid,
                    "dealer": o.get("dealer"),
                    "brand": o.get("brand"),
                    "kaiten_id": o.get("kaiten_id"),
                    "kaiten_url": o.get("kaiten_url"),
                    "inactive_hours": age_hours,
                    "suggested_comment": (
                        f"Конвейер E.Car: напоминание — заказ «{o.get('dealer')} / {o.get('brand')}» "
                        f"ожидает {wait_label} уже {int(age_hours)} ч. Подскажите, пожалуйста, статус или напишите правки."
                    ),
                }
            )

    return {
        "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "idle_orders": idle_orders,
        "kam_reminders": kam_reminders,
        "kam_inactive_threshold_hours": kam_inactive_hours,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="E.Car Conveyor v2 CLI")
    parser.add_argument("--graph", action="store_true", help="Вывести граф узлов и контролёров v2")
    parser.add_argument("--cache", metavar="BRAND", help="Проверить кэш импортера для бренда")
    parser.add_argument("--model", metavar="MODEL", help="Уточнить модель для --cache")
    parser.add_argument("--feed", metavar="PATH", help="Разобрать таблицу или фид дилера")
    parser.add_argument("--orchestrator-check", action="store_true", help="Проверить простой узлов и неактивность KAM")
    parser.add_argument("--kam-hours", type=float, default=24.0, help="Порог неактивности KAM в часах (по умолчанию 24)")
    args = parser.parse_args()

    if args.graph:
        print(json.dumps({"nodes": NODES, "kaiten_columns": KAITEN_COLUMNS_V2}, ensure_ascii=False, indent=2))
    elif args.cache:
        print(json.dumps(check_importer_cache(args.cache, args.model), ensure_ascii=False, indent=2))
    elif args.feed:
        print(json.dumps(parse_feed_or_table(args.feed), ensure_ascii=False, indent=2))
    elif args.orchestrator_check:
        print(json.dumps(orchestrator_check(args.kam_hours), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
