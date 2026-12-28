#!/usr/bin/env python3
"""Расчёт метрик эффективности конвейера E.Car v2 для локального UI и отчётов.

Считает по реальным логам (Интеграции/state/* и Интеграции/learn/lessons.jsonl):
- скорость прохождения заказов (среднее время до согласования/готовности);
- количество пересборок (ревизий) и % сдачи с первого раза;
- эффективность каждого узла 0–11 и контролёров 2.1, 3.1, 6.1, 7.1, 9;
- активность KAM и список заказов, требующих напоминания.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
from pathlib import Path
from typing import Any

from conveyor_v2.pipeline import NODES, KAITEN_COLUMNS_V2, orchestrator_check, parse_iso, utc_now

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "Интеграции" / "state"
LEARN_DIR = ROOT / "Интеграции" / "learn"


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


# Маппинг старых номеров постов из lessons.jsonl в новые узлы v2
LEGACY_POST_TO_V2 = {
    "0": "0",
    "1": "2",
    "2": "3",
    "3": "3.1",
    "5": "5-6",
    "6": "5-6",
    "7": "6.1",
    "8": "7",
    "9": "8",
    "10": "10",
    "process": "11",
}


def compute_metrics(kam_hours: float = 24.0) -> dict[str, Any]:
    orders: dict[str, dict[str, Any]] = _read_json(STATE_DIR / "orders.json", {})
    worklog = _read_jsonl(STATE_DIR / "worklog.jsonl")
    events = _read_jsonl(STATE_DIR / "events.jsonl")
    lessons = _read_jsonl(LEARN_DIR / "lessons.jsonl")
    defaults = _read_json(LEARN_DIR / "checklist_defaults.json", [])

    now = utc_now()
    total_orders = len(orders)
    by_status = collections.Counter()
    cycle_hours: list[float] = []
    orders_list: list[dict[str, Any]] = []

    rework_by_order: collections.Counter[str] = collections.Counter()
    rework_by_node: collections.Counter[str] = collections.Counter()
    reason_counts: collections.Counter[str] = collections.Counter()
    approved_rounds: list[int] = []
    failures_count = 0

    for rec in lessons:
        kind = rec.get("kind")
        if kind == "rework":
            if rec.get("order"):
                rework_by_order[rec["order"]] += 1
            for r in rec.get("reasons") or []:
                reason_counts[r] += 1
            raw_posts = str(rec.get("post") or "").replace(" ", "").split(",")
            mapped = {LEGACY_POST_TO_V2.get(p, "11") for p in raw_posts if p}
            for nid in mapped or {"11"}:
                rework_by_node[nid] += 1
        elif kind == "approved":
            try:
                approved_rounds.append(int(rec.get("rounds", 0)))
            except Exception:
                pass
        elif kind == "failure":
            failures_count += 1
            rework_by_node["11"] += 1

    active_by_node: collections.Counter[str] = collections.Counter()

    for oid, o in orders.items():
        status = o.get("status") or "unknown"
        by_status[status] += 1

        created = parse_iso(o.get("created"))
        updated = parse_iso(o.get("updated"))
        if status in ("done", "approved") and created and updated and updated >= created:
            hrs = (updated - created).total_seconds() / 3600.0
            if 0.05 <= hrs <= 720:
                cycle_hours.append(hrs)

        stage_raw = str(o.get("stage", 0))
        v2_stage = LEGACY_POST_TO_V2.get(stage_raw, stage_raw)
        if status in ("queued", "in_progress", "revision", "waiting_approval", "price_approval"):
            active_by_node[v2_stage] += 1

        inactive_h = round((now - updated).total_seconds() / 3600.0, 1) if updated else None
        folder = o.get("folder") or oid
        revs = max(rework_by_order.get(folder, 0), rework_by_order.get(oid, 0), int(o.get("gen_no") or 1) - 1)

        orders_list.append(
            {
                "id": oid,
                "dealer": o.get("dealer") or "—",
                "brand": o.get("brand") or "—",
                "marketplaces": o.get("marketplaces") or [],
                "status": status,
                "stage": v2_stage,
                "revisions": revs,
                "kaiten_id": o.get("kaiten_id"),
                "kaiten_url": o.get("kaiten_url"),
                "updated": o.get("updated"),
                "inactive_hours": inactive_h,
                "needs_kam_ping": bool(
                    status in ("waiting_approval", "price_approval")
                    and inactive_h is not None
                    and inactive_h >= kam_hours
                ),
            }
        )

    orders_list.sort(key=lambda x: (x["status"] == "done", -(x["inactive_hours"] or 0)))

    total_rebuilds = sum(rework_by_order.values())
    first_pass_count = sum(1 for r in approved_rounds if r == 0)
    first_pass_rate = round(100.0 * first_pass_count / len(approved_rounds), 1) if approved_rounds else None
    avg_cycle_hours = round(sum(cycle_hours) / len(cycle_hours), 1) if cycle_hours else None
    avg_rounds = round(sum(approved_rounds) / len(approved_rounds), 2) if approved_rounds else 0.0

    # Оценка эффективности каждого узла (0..100%)
    node_stats: list[dict[str, Any]] = []
    base_volume = max(total_orders, 1)
    for node in NODES:
        nid = node["id"]
        reworks = rework_by_node.get(nid, 0)
        # Чем меньше пересборок приходится на узел относительно объёма заказов, тем выше эффективность
        eff = round(max(0.0, 100.0 * (1.0 - reworks / (base_volume + reworks))), 1)
        node_stats.append(
            {
                "id": nid,
                "name": node["name"],
                "kind": node["kind"],
                "description": node["description"],
                "active_orders": active_by_node.get(nid, 0),
                "reworks": reworks,
                "efficiency_pct": eff,
                "checklist_count": len(node.get("checklist") or []),
                "checklist": node.get("checklist") or [],
            }
        )

    orch = orchestrator_check(kam_hours)

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "total_orders": total_orders,
            "active_orders": sum(
                by_status[s] for s in ("queued", "in_progress", "revision", "waiting_approval", "price_approval")
            ),
            "done_orders": by_status["done"] + by_status["approved"],
            "avg_cycle_hours": avg_cycle_hours,
            "total_rebuilds": total_rebuilds,
            "first_pass_rate_pct": first_pass_rate,
            "avg_rework_rounds": avg_rounds,
            "failures": failures_count,
            "idle_orders_count": len(orch["idle_orders"]),
            "kam_reminders_count": len(orch["kam_reminders"]),
            "learned_checklist_rules": len(defaults) if isinstance(defaults, list) else 0,
            "by_status": dict(by_status),
        },
        "nodes": node_stats,
        "kaiten_columns": KAITEN_COLUMNS_V2,
        "top_rework_reasons": [{"reason": k, "count": v} for k, v in reason_counts.most_common(8)],
        "orchestrator": orch,
        "orders": orders_list,
        "recent_worklog": worklog[-15:][::-1],
        "recent_events": events[-10:][::-1],
    }


if __name__ == "__main__":
    print(json.dumps(compute_metrics(), ensure_ascii=False, indent=2))
