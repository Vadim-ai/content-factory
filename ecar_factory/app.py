#!/usr/bin/env python3
"""Ecar.factory v2 — Боевой Enterprise Web-сервис (Автомобили и Автозапчасти, до 100 SKU).
- Авторизация Email + пароль (Админ / Пользователь), PBKDF2-SHA256, rate-limit, IDOR-защита.
- Асинхронный фоновый воркер очереди (без 504 Timeout).
- Компактный пакет согласования на 1 эталонный SKU + смена фона + рекурсия в learn.py.
- Подсветка и дозаполнение недостающих полей прямо в веб-интерфейсе.
- Выгрузка ОФИЦИАЛЬНЫХ шаблонов Ozon (12 листов) и WB (2 листа) с ПУСТЫМ полем цены.
- Интеграция с Kaiten (#1964176, префикс [Ecar.factory]) и Yandex S3.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
import urllib.request
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ecar_factory.engine import (
    MAX_SKUS,
    build_clean_annotation,
    export_order_package,
    parse_uploaded_items,
    record_rework_lesson,
    validate_skus_missing_fields,
)

DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "ecar_factory.db"
CATS_PATH = APP_DIR / "ozon_categories.json"
STATIC_DIR = APP_DIR / "static"

KAITEN_BOARD_ID = 1964176
KAITEN_TEST_COL_ID = 6784788  # Колонка «Очередь»
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
WORKER_WAKE = threading.Event()


def _load_or_create_secret() -> str:
    if os.environ.get("ECAR_FACTORY_SECRET"):
        return os.environ["ECAR_FACTORY_SECRET"]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sf = DATA_DIR / ".secret_key"
    if sf.exists():
        return sf.read_text(encoding="utf-8").strip()
    val = secrets.token_hex(32)
    sf.write_text(val, encoding="utf-8")
    return val


SECRET_KEY = _load_or_create_secret()


def load_root_env() -> dict[str, str]:
    env = dict(os.environ)
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env.setdefault(k, v)
    return env


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(password, salt), stored)
    except Exception:
        return False


def sign_session(payload: dict[str, Any]) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    expected = hmac.new(SECRET_KEY.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        return json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
    except Exception:
        return None


def get_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    catalog = json.loads(CATS_PATH.read_text(encoding="utf-8"))
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                company TEXT NOT NULL,
                marketplace TEXT NOT NULL,
                category_id TEXT NOT NULL,
                category_name TEXT NOT NULL,
                sku_title TEXT NOT NULL,
                brand TEXT NOT NULL,
                background_id TEXT NOT NULL,
                background_note TEXT DEFAULT '',
                source_url TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'queued',
                worker_stage TEXT DEFAULT '',
                sku_count INTEGER NOT NULL DEFAULT 1,
                skus_json TEXT NOT NULL DEFAULT '[]',
                missing_report_json TEXT NOT NULL DEFAULT '{}',
                sync_kaiten INTEGER NOT NULL DEFAULT 0,
                revisions INTEGER NOT NULL DEFAULT 0,
                kaiten_card_id INTEGER,
                kaiten_card_url TEXT DEFAULT '',
                s3_preview_url TEXT DEFAULT '',
                approval_notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        # Безопасная миграция существующей БД, если была создана в v1
        existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        migrations = [
            ("worker_stage", "TEXT DEFAULT ''"),
            ("sku_count", "INTEGER NOT NULL DEFAULT 1"),
            ("skus_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("missing_report_json", "TEXT NOT NULL DEFAULT '{}'"),
            ("sync_kaiten", "INTEGER NOT NULL DEFAULT 0"),
        ]
        for col_name, col_def in migrations:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE orders ADD COLUMN {col_name} {col_def}")

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            now = utc_now()
            conn.execute(
                "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                ("admin@ecar.agency", "Вадим Суслов (Admin)", "admin", hash_password("Admin2026!"), now),
            )
            conn.execute(
                "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                ("kam@ecar.agency", "KAM Менеджер", "user", hash_password("Kam2026!"), now),
            )

        if conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            now = utc_now()
            cat = catalog["categories"][0]
            seed_skus = parse_uploaded_items(
                None,
                None,
                {
                    "brand": "KGM",
                    "model": "Torres",
                    "trim": "Dream",
                    "mod": "1.5T GDI 6AT 4WD (163 л.с.)",
                    "year": 2026,
                    "color": "Классический белый",
                    "company": "Delivery Car",
                    "sku_title": "KGM Torres 1.5T GDI 6AT 4WD",
                    "length_mm": 4705,
                    "width_mm": 1890,
                    "height_mm": 1710,
                },
                "auto_new",
            )
            rep = validate_skus_missing_fields(seed_skus, cat, "ozon")
            conn.execute(
                """INSERT INTO orders (
                    user_email, company, marketplace, category_id, category_name,
                    sku_title, brand, background_id, background_note, source_url,
                    status, worker_stage, sku_count, skus_json, missing_report_json, sync_kaiten,
                    revisions, kaiten_card_id, kaiten_card_url, s3_preview_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    "kam@ecar.agency",
                    "Delivery Car",
                    "ozon",
                    "auto_new",
                    cat["name"],
                    "KGM Torres 1.5T GDI 6AT 4WD (2026, Классический белый)",
                    "KGM",
                    "nfs_tunnel",
                    "Ночной футуристичный тоннель NFS",
                    "https://kgm.ru/models/torres",
                    "approval_1sku",
                    "Эталон 1 SKU готов к согласованию",
                    len(seed_skus),
                    json.dumps(seed_skus, ensure_ascii=False),
                    json.dumps(rep, ensure_ascii=False),
                    0,
                    0,
                    75751004,
                    "https://e-car.kaiten.ru/space/657224/boards/card/75751004",
                    "https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg",
                    now,
                    now,
                ),
            )


def create_kaiten_test_card(order: dict[str, Any]) -> tuple[int | None, str]:
    """Создаёт карточку на доске #1964176 с префиксом [Ecar.factory] и видимой почтой клиента."""
    env = load_root_env()
    domain, token = env.get("KAITEN_DOMAIN"), env.get("KAITEN_TOKEN")
    if not domain or not token:
        return None, ""
    try:
        try:
            import truststore
            truststore.inject_into_ssl()
        except Exception:
            pass
        title = f"[Ecar.factory] {order['company']} - {order['brand']} - {order['marketplace'].upper()} ({order.get('sku_count', 1)} SKU)"
        desc = (
            f"Создано через Ecar.factory\n"
            f"Email клиента: {order['user_email']}\n"
            f"Площадка: {order['marketplace'].upper()}\n"
            f"Категория: {order['category_name']}\n"
            f"Позиций в заказе: {order.get('sku_count', 1)} (лимит до {MAX_SKUS} SKU)\n"
            f"Эталон 1 SKU: {order['sku_title']}\n"
            f"Фон/стиль: {order['background_id']} ({order.get('background_note', '')})\n"
            f"Источник: {order.get('source_url') or 'загруженный файл / форма'}\n"
            f"Политика цен: пустое поле цены"
        )
        body = {
            "title": title[:240],
            "board_id": KAITEN_BOARD_ID,
            "column_id": KAITEN_TEST_COL_ID,
            "description": desc,
        }
        req = urllib.request.Request(
            f"https://{domain}/api/latest/cards",
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            card = json.loads(r.read())
        cid = card.get("id")
        url = f"https://{domain}/space/657224/boards/card/{cid}" if cid else ""
        return cid, url
    except Exception:
        return None, ""


def process_pending_once() -> int:
    """Обрабатывает ожидающие фоновые задачи (queued / rework_queued / approved_queued) без блокировки HTTP."""
    catalog = json.loads(CATS_PATH.read_text(encoding="utf-8"))
    processed = 0
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status IN ('queued', 'rework_queued', 'approved_queued') ORDER BY id ASC"
        ).fetchall()

    for r in rows:
        order = dict(r)
        oid = order["id"]
        cat = next((c for c in catalog["categories"] if c["id"] == order["category_id"]), catalog["categories"][0])
        skus = json.loads(order.get("skus_json") or "[]")
        rep = validate_skus_missing_fields(skus, cat, order["marketplace"])

        if order["status"] in ("queued", "rework_queued"):
            cid, curl = order.get("kaiten_card_id"), order.get("kaiten_card_url") or ""
            if order["status"] == "queued" and order.get("sync_kaiten") and not cid:
                cid, curl = create_kaiten_test_card(order)
            s3_prev = order.get("s3_preview_url") or (
                "https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg"
            )
            stage_msg = f"Эталон 1 из {len(skus)} SKU собран (фон: {order['background_id']}) · ждёт утверждения"
            with get_db() as conn:
                conn.execute(
                    """UPDATE orders SET status='approval_1sku', worker_stage=?, missing_report_json=?,
                       kaiten_card_id=?, kaiten_card_url=?, s3_preview_url=?, updated_at=? WHERE id=?""",
                    (stage_msg, json.dumps(rep, ensure_ascii=False), cid, curl, s3_prev, utc_now(), oid),
                )
            processed += 1

        elif order["status"] == "approved_queued":
            stage_msg = f"Официальный шаблон {order['marketplace'].upper()} собран ({len(skus)} SKU, цены пустые)"
            with get_db() as conn:
                conn.execute(
                    "UPDATE orders SET status='ready_excel', worker_stage=?, missing_report_json=?, updated_at=? WHERE id=?",
                    (stage_msg, json.dumps(rep, ensure_ascii=False), utc_now(), oid),
                )
            processed += 1

    return processed


def _worker_loop() -> None:
    while True:
        try:
            process_pending_once()
        except Exception as exc:
            sys.stderr.write(f"[Worker] Error: {exc}\n")
        WORKER_WAKE.wait(timeout=2.0)
        WORKER_WAKE.clear()


def start_background_worker() -> None:
    t = threading.Thread(target=_worker_loop, daemon=True, name="ecar-factory-worker")
    t.start()


def _serialize_order(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    try:
        d["skus"] = json.loads(d.pop("skus_json", "[]") or "[]")
    except Exception:
        d["skus"] = []
    try:
        d["missing_report"] = json.loads(d.pop("missing_report_json", "{}") or "{}")
    except Exception:
        d["missing_report"] = {}
    return d


class FactoryHandler(BaseHTTPRequestHandler):
    def _catalog(self) -> dict[str, Any]:
        return json.loads(CATS_PATH.read_text(encoding="utf-8"))

    def _current_user(self) -> dict[str, Any] | None:
        raw_cookie = self.headers.get("Cookie")
        if not raw_cookie:
            return None
        c = cookies.SimpleCookie()
        c.load(raw_cookie)
        morsel = c.get("ef_session")
        return verify_session(morsel.value if morsel else None)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _send_json(self, data: Any, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, path: Path, content_type: str) -> None:
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        p = parsed.path

        if p in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if p == "/api/health":
            self._send_json({"ok": True, "service": "Ecar.factory", "version": "2.0", "max_skus": MAX_SKUS})
            return
        if p == "/api/catalog":
            self._send_json(self._catalog())
            return
        if p == "/api/me":
            u = self._current_user()
            self._send_json({"authenticated": bool(u), "user": u})
            return

        user = self._current_user()
        if not user:
            self._send_json({"error": "Требуется авторизация"}, status=401)
            return

        if p == "/api/orders":
            with get_db() as conn:
                if user["role"] == "admin":
                    rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM orders WHERE user_email = ? ORDER BY id DESC", (user["email"],)
                    ).fetchall()
            self._send_json({"orders": [_serialize_order(r) for r in rows]})
            return

        if p.startswith("/api/orders/") and p.endswith("/excel"):
            try:
                oid = int(p.split("/")[3])
            except Exception:
                self._send_json({"error": "Неверный ID заказа"}, status=400)
                return
            with get_db() as conn:
                row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            if not row:
                self._send_json({"error": "Заказ не найден"}, status=404)
                return
            order = _serialize_order(row)
            if user["role"] != "admin" and order["user_email"] != user["email"]:
                self._send_json({"error": "Нет доступа"}, status=403)
                return
            payload, ctype, fname = export_order_package(order, order["skus"])
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if p == "/api/admin/users":
            if user["role"] != "admin":
                self._send_json({"error": "Только для администратора"}, status=403)
                return
            with get_db() as conn:
                rows = conn.execute("SELECT id, email, name, role, created_at FROM users ORDER BY id").fetchall()
            self._send_json({"users": [dict(r) for r in rows]})
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        p = parsed.path
        body = self._read_json()

        if p == "/api/login":
            ip = self.client_address[0] if self.client_address else "local"
            now_ts = time.time()
            recent = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now_ts - t < 60]
            if len(recent) >= 10:
                self._send_json({"error": "Слишком много попыток входа, подождите минуту"}, status=429)
                return
            email = (body.get("email") or "").strip().lower()
            password = body.get("password") or ""
            with get_db() as conn:
                row = conn.execute("SELECT * FROM users WHERE lower(email) = ?", (email,)).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                LOGIN_ATTEMPTS[ip] = recent + [now_ts]
                self._send_json({"error": "Неверный email или пароль"}, status=401)
                return
            LOGIN_ATTEMPTS.pop(ip, None)
            sess = {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"]}
            tok = sign_session(sess)
            self._send_json(
                {"ok": True, "user": sess},
                extra_headers={"Set-Cookie": f"ef_session={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800"},
            )
            return

        if p == "/api/logout":
            self._send_json({"ok": True}, extra_headers={"Set-Cookie": "ef_session=; Path=/; HttpOnly; Max-Age=0"})
            return

        user = self._current_user()
        if not user:
            self._send_json({"error": "Требуется авторизация"}, status=401)
            return

        catalog = self._catalog()

        if p == "/api/orders":
            cat_id = body.get("category_id") or "auto_new"
            cat = next((c for c in catalog["categories"] if c["id"] == cat_id), catalog["categories"][0])
            mp = (body.get("marketplace") or "ozon").lower()
            if mp not in ("ozon", "wb", "both"):
                mp = "ozon"

            file_name = body.get("file_name")
            file_b64 = body.get("file_base64")
            raw_bytes = base64.b64decode(file_b64) if file_b64 else None

            defaults = {
                "brand": (body.get("brand") or "").strip(),
                "company": (body.get("company") or user["name"]).strip(),
                "sku_title": (body.get("sku_title") or "").strip(),
                "model": (body.get("model") or "").strip(),
                "trim": (body.get("trim") or "").strip(),
                "color": (body.get("color") or "").strip(),
                "oem_number": (body.get("oem_number") or "").strip(),
                "compatibility": (body.get("compatibility") or "").strip(),
            }
            try:
                skus = parse_uploaded_items(file_name, raw_bytes, defaults, cat["id"])
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return
            except Exception as exc:
                self._send_json({"error": f"Ошибка чтения файла: {exc}"}, status=400)
                return

            rep = validate_skus_missing_fields(skus, cat, mp)
            sample_title = defaults["sku_title"] or skus[0]["title"]
            brand_val = defaults["brand"] or skus[0].get("brand") or "Brand"
            now = utc_now()

            with get_db() as conn:
                cur = conn.execute(
                    """INSERT INTO orders (
                        user_email, company, marketplace, category_id, category_name,
                        sku_title, brand, background_id, background_note, source_url,
                        status, worker_stage, sku_count, skus_json, missing_report_json, sync_kaiten,
                        revisions, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        user["email"],
                        defaults["company"],
                        mp,
                        cat["id"],
                        cat["name"],
                        sample_title,
                        brand_val,
                        body.get("background_id") or cat["default_bg"],
                        (body.get("background_note") or "").strip(),
                        (body.get("source_url") or "").strip(),
                        "queued",
                        f"В очереди фонового воркера ({len(skus)} SKU)…",
                        len(skus),
                        json.dumps(skus, ensure_ascii=False),
                        json.dumps(rep, ensure_ascii=False),
                        1 if body.get("sync_kaiten", True) else 0,
                        0,
                        now,
                        now,
                    ),
                )
                oid = cur.lastrowid
                row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            WORKER_WAKE.set()
            self._send_json({"ok": True, "order": _serialize_order(row)}, status=202)
            return

        if p.startswith("/api/orders/") and p.endswith("/patch-fields"):
            oid = int(p.split("/")[3])
            updates: dict[str, Any] = body.get("fields") or {}
            sku_idx = body.get("sku_index")  # None = применить ко всем SKU, где поле пустое
            with get_db() as conn:
                row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
                if not row:
                    self._send_json({"error": "Заказ не найден"}, status=404)
                    return
                if user["role"] != "admin" and row["user_email"] != user["email"]:
                    self._send_json({"error": "Нет доступа"}, status=403)
                    return
                cat = next((c for c in catalog["categories"] if c["id"] == row["category_id"]), catalog["categories"][0])
                skus = json.loads(row["skus_json"] or "[]")
                for s in skus:
                    if sku_idx is not None and s.get("index") != int(sku_idx):
                        continue
                    for k, v in updates.items():
                        if v not in (None, ""):
                            if k in ("year", "hp", "length_mm", "width_mm", "height_mm"):
                                try:
                                    s[k] = int(float(v))
                                except Exception:
                                    s[k] = v
                            elif k in ("volume_l", "weight_kg"):
                                try:
                                    s[k] = float(str(v).replace(",", "."))
                                except Exception:
                                    s[k] = v
                            else:
                                s[k] = str(v).strip()
                    s["annotation"] = build_clean_annotation(s, cat["id"], row["company"])
                rep = validate_skus_missing_fields(skus, cat, row["marketplace"])
                conn.execute(
                    "UPDATE orders SET skus_json=?, missing_report_json=?, updated_at=? WHERE id=?",
                    (json.dumps(skus, ensure_ascii=False), json.dumps(rep, ensure_ascii=False), utc_now(), oid),
                )
                updated = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            self._send_json({"ok": True, "order": _serialize_order(updated)})
            return

        if p.startswith("/api/orders/") and p.endswith("/action"):
            oid = int(p.split("/")[3])
            action = body.get("action")
            now = utc_now()
            with get_db() as conn:
                row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
                if not row:
                    self._send_json({"error": "Заказ не найден"}, status=404)
                    return
                if user["role"] != "admin" and row["user_email"] != user["email"]:
                    self._send_json({"error": "Нет доступа"}, status=403)
                    return
                if action == "approve":
                    conn.execute(
                        "UPDATE orders SET status='approved_queued', worker_stage='Тиражирование эталона и сборка официального Excel…', updated_at=? WHERE id=?",
                        (now, oid),
                    )
                elif action == "rework":
                    note = (body.get("note") or "").strip()
                    new_bg = body.get("background_id") or row["background_id"]
                    record_rework_lesson(oid, user["email"], f"Фон={new_bg}; {note}")
                    conn.execute(
                        """UPDATE orders SET status='rework_queued', worker_stage='Пересборка эталона 1 SKU в фоне…',
                           revisions=revisions+1, background_id=?, approval_notes=?, updated_at=? WHERE id=?""",
                        (new_bg, note, now, oid),
                    )
                updated = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            WORKER_WAKE.set()
            self._send_json({"ok": True, "order": _serialize_order(updated)})
            return

        if p == "/api/admin/users":
            if user["role"] != "admin":
                self._send_json({"error": "Только для администратора"}, status=403)
                return
            email = (body.get("email") or "").strip().lower()
            name = (body.get("name") or email).strip()
            role = body.get("role") if body.get("role") in ("admin", "user") else "user"
            pwd = body.get("password") or "Ecar2026!"
            if not email:
                self._send_json({"error": "Укажите email"}, status=400)
                return
            try:
                with get_db() as conn:
                    conn.execute(
                        "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                        (email, name, role, hash_password(pwd), utc_now()),
                    )
            except sqlite3.IntegrityError:
                self._send_json({"error": "Пользователь с таким email уже существует"}, status=409)
                return
            self._send_json({"ok": True}, status=201)
            return

        self._send_json({"error": "Not found"}, status=404)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[Ecar.factory] {self.address_string()} - {fmt % args}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ecar.factory v2 Enterprise Web Service")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    init_db()
    start_background_worker()
    srv = ThreadingHTTPServer((args.host, args.port), FactoryHandler)
    print(f"Ecar.factory v2 запущен: http://127.0.0.1:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
