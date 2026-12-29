#!/usr/bin/env python3
"""Ecar.factory — Enterprise Web Service (Auth + Universal Product Pipeline + Compact 1-SKU Approval + Excel Download + Kaiten/S3).

Zero heavy web framework dependencies (Python stdlib + openpyxl): deploys cleanly on HIXX VPS or locally.
Запуск:
  python3 ecar_factory/app.py --host 0.0.0.0 --port 8080
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import sys
import urllib.request
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import openpyxl
from openpyxl.styles import Font, PatternFill

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "ecar_factory.db"
CATS_PATH = APP_DIR / "ozon_categories.json"
STATIC_DIR = APP_DIR / "static"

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
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
KAITEN_BOARD_ID = 1964176
KAITEN_TEST_COL_ID = 6784788  # Колонка «Очередь» (тестовый периметр)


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
        salt, hex_dk = stored.split("$", 1)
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
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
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
                status TEXT NOT NULL DEFAULT 'approval_1sku',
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
        # Seed default Admin & Demo User if empty
        cur = conn.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            now = utc_now()
            conn.execute(
                "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                ("admin@ecar.agency", "Вадим Суслов (Admin)", "admin", hash_password("Admin2026!"), now),
            )
            conn.execute(
                "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                ("kam@ecar.agency", "KAM Менеджер", "user", hash_password("Kam2026!"), now),
            )
        # Seed 1 compact example order (1 SKU) if empty
        cur = conn.execute("SELECT COUNT(*) FROM orders")
        if cur.fetchone()[0] == 0:
            now = utc_now()
            conn.execute(
                """INSERT INTO orders (
                    user_email, company, marketplace, category_id, category_name,
                    sku_title, brand, background_id, background_note, source_url,
                    status, revisions, kaiten_card_id, kaiten_card_url, s3_preview_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    "kam@ecar.agency",
                    "Delivery Car",
                    "ozon",
                    "auto_new",
                    "Автомобили новые",
                    "KGM Torres 1.5T GDI 6AT 4WD (2026, Классический белый)",
                    "KGM",
                    "nfs_tunnel",
                    "Ночной футуристичный тоннель NFS",
                    "https://kgm.ru/models/torres",
                    "approval_1sku",
                    0,
                    75751004,
                    "https://e-car.kaiten.ru/space/657224/boards/card/75751004",
                    "https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg",
                    now,
                    now,
                ),
            )


def create_kaiten_test_card(order: dict[str, Any]) -> tuple[int | None, str]:
    """Создаёт карточку в тестовом периметре Kaiten с видимой почтой клиента."""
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
        title = f"[Ecar.factory TEST] {order['company']} - {order['brand']} - {order['marketplace'].upper()} - {order['sku_title'][:50]}"
        desc = (
            f"Создано через Ecar.factory (Enterprise Web)\n"
            f"Email клиента: {order['user_email']}\n"
            f"Площадка: {order['marketplace'].upper()}\n"
            f"Категория Ozon: {order['category_name']}\n"
            f"Фон/стиль: {order['background_id']} ({order.get('background_note', '')})\n"
            f"Источник / фид: {order.get('source_url') or '—'}\n"
            f"Режим согласования: компактный пакет (1 эталонный SKU)"
        )
        body = {
            "title": title,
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


def build_marketplace_excel(order: dict[str, Any], catalog: dict[str, Any]) -> bytes:
    """Генерирует готовую Excel-таблицу для скачивания прямо с сайта — формат зависит от выбранной площадки (Ozon / WB / Ozon+WB)."""
    wb = openpyxl.Workbook()
    cat = next((c for c in catalog["categories"] if c["id"] == order["category_id"]), catalog["categories"][0])
    mp = order["marketplace"].lower()

    header_fill = PatternFill("solid", fgColor="6D28D9")
    header_font = Font(color="FFFFFF", bold=True)

    def style_header(ws, cols: list[str]) -> None:
        ws.append(cols)
        for idx in range(1, len(cols) + 1):
            cell = ws.cell(row=1, column=idx)
            cell.fill = header_fill
            cell.font = header_font
            ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = 24

    first_sheet_used = False

    if mp in ("ozon", "both"):
        ws = wb.active
        ws.title = "Ozon — Выгрузка"
        first_sheet_used = True
        cols = [
            "Артикул*",
            "Название товара*",
            "Категория Ozon*",
            "Type ID Ozon",
            "Бренд*",
            "Цена, ₽",
            "Аннотация (до 6000 зн.)",
            "Ссылка на главное фото (S3)",
            "Ссылки на доп. фото (S3)",
            "Фон / стиль",
            "Email клиента",
        ] + cat["required_attrs"]
        style_header(ws, cols)
        sku_code = f"EF-OZ-{order['id']:04d}"
        row = [
            sku_code,
            order["sku_title"],
            cat["name"],
            cat["ozon_type_id"],
            order["brand"],
            "",
            f"{order['sku_title']} от {order['company']}. Категория: {cat['name']}. Проверено контролёрами Ecar.factory.",
            order.get("s3_preview_url") or "",
            "",
            order["background_id"],
            order["user_email"],
        ] + ["Заполнено по паспорту"] * len(cat["required_attrs"])
        ws.append(row)

    if mp in ("wb", "both"):
        ws = wb.create_sheet("WB — Выгрузка") if first_sheet_used else wb.active
        ws.title = "WB — Выгрузка"
        cols = [
            "Артикул продавца*",
            "Предмет WB*",
            "Бренд*",
            "Наименование (до 60 зн.)*",
            "Описание (до 5000 зн.)",
            "Медиафайлы (S3 через ;)",
            "Фон / стиль",
            "Email клиента",
        ] + cat["required_attrs"]
        style_header(ws, cols)
        sku_code = f"EF-WB-{order['id']:04d}"
        row = [
            sku_code,
            cat["wb_subject"],
            order["brand"],
            order["sku_title"][:60],
            f"{order['sku_title']} — {order['company']}. Подготовлено в Ecar.factory для Wildberries.",
            order.get("s3_preview_url") or "",
            order["background_id"],
            order["user_email"],
        ] + ["Заполнено по паспорту"] * len(cat["required_attrs"])
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class FactoryHandler(BaseHTTPRequestHandler):
    catalog = json.loads(CATS_PATH.read_text(encoding="utf-8"))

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
            self._send_json({"ok": True, "service": "Ecar.factory", "version": "1.0"})
            return
        if p == "/api/catalog":
            self._send_json(self.catalog)
            return
        if p == "/api/me":
            u = self._current_user()
            self._send_json({"authenticated": bool(u), "user": u})
            return

        # Protected endpoints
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
            self._send_json({"orders": [dict(r) for r in rows]})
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
            order = dict(row)
            if user["role"] != "admin" and order["user_email"] != user["email"]:
                self._send_json({"error": "Нет доступа"}, status=403)
                return
            xlsx = build_marketplace_excel(order, self.catalog)
            fname = f"ecar_factory_{order['marketplace']}_order_{oid}.xlsx"
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(xlsx)))
            self.end_headers()
            self.wfile.write(xlsx)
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
            now_ts = dt.datetime.now().timestamp()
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
            self._send_json(
                {"ok": True},
                extra_headers={"Set-Cookie": "ef_session=; Path=/; HttpOnly; Max-Age=0"},
            )
            return

        user = self._current_user()
        if not user:
            self._send_json({"error": "Требуется авторизация"}, status=401)
            return

        if p == "/api/orders":
            cat_id = body.get("category_id") or "auto_new"
            cat = next((c for c in self.catalog["categories"] if c["id"] == cat_id), self.catalog["categories"][0])
            mp = (body.get("marketplace") or "ozon").lower()
            if mp not in ("ozon", "wb", "both"):
                mp = "ozon"
            order_data = {
                "user_email": user["email"],
                "company": (body.get("company") or user["name"]).strip(),
                "marketplace": mp,
                "category_id": cat["id"],
                "category_name": cat["name"],
                "sku_title": (body.get("sku_title") or "Новый товар SKU").strip(),
                "brand": (body.get("brand") or "Brand").strip(),
                "background_id": body.get("background_id") or cat["default_bg"],
                "background_note": (body.get("background_note") or "").strip(),
                "source_url": (body.get("source_url") or "").strip(),
            }
            cid, curl = (None, "")
            if body.get("sync_kaiten", True):
                cid, curl = create_kaiten_test_card(order_data)
            now = utc_now()
            with get_db() as conn:
                cur = conn.execute(
                    """INSERT INTO orders (
                        user_email, company, marketplace, category_id, category_name,
                        sku_title, brand, background_id, background_note, source_url,
                        status, revisions, kaiten_card_id, kaiten_card_url, s3_preview_url, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        order_data["user_email"],
                        order_data["company"],
                        order_data["marketplace"],
                        order_data["category_id"],
                        order_data["category_name"],
                        order_data["sku_title"],
                        order_data["brand"],
                        order_data["background_id"],
                        order_data["background_note"],
                        order_data["source_url"],
                        "approval_1sku",
                        0,
                        cid,
                        curl,
                        "https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg",
                        now,
                        now,
                    ),
                )
                oid = cur.lastrowid
                row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            self._send_json({"ok": True, "order": dict(row)}, status=201)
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
                if action == "approve":
                    conn.execute("UPDATE orders SET status='ready_excel', updated_at=? WHERE id=?", (now, oid))
                elif action == "rework":
                    note = (body.get("note") or "").strip()
                    new_bg = body.get("background_id") or row["background_id"]
                    conn.execute(
                        "UPDATE orders SET status='approval_1sku', revisions=revisions+1, background_id=?, approval_notes=?, updated_at=? WHERE id=?",
                        (new_bg, note, now, oid),
                    )
                updated = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            self._send_json({"ok": True, "order": dict(updated)})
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
    parser = argparse.ArgumentParser(description="Ecar.factory Enterprise Web Service")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    init_db()
    srv = ThreadingHTTPServer((args.host, args.port), FactoryHandler)
    print(f"Ecar.factory запущен: http://127.0.0.1:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
