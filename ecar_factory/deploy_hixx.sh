#!/usr/bin/env bash
# Авто-развёртывание Ecar.factory на сервере HIXX (Ubuntu/Debian VPS).
# Использование:
#   bash ecar_factory/deploy_hixx.sh [ДОМЕН_ИЛИ_IP]
set -euo pipefail

DOMAIN="${1:-_}"
APP_DIR="/opt/ecar-factory"
REPO="https://github.com/Vadim-ai/content-factory.git"

echo "=== 1. Клонирование / обновление репозитория ==="
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR"
fi

cd "$APP_DIR"
mkdir -p ecar_factory/data

echo "=== 2. Установка зависимостей Python ==="
if ! python3 -c "import openpyxl" >/dev/null 2>&1; then
  python3 -m pip install --break-system-packages openpyxl 2>/dev/null || pip3 install openpyxl
fi

echo "=== 3. Подготовка .env (если ещё нет) ==="
if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  echo "ECAR_FACTORY_SECRET=$(openssl rand -hex 24)" >> "$APP_DIR/.env"
  echo "ВАЖНО: заполните KAITEN_TOKEN и ключи S3 в $APP_DIR/.env"
fi

echo "=== 4. Настройка systemd-сервиса ecar-factory ==="
cat >/etc/systemd/system/ecar-factory.service <<EOF
[Unit]
Description=Ecar.factory Enterprise Web Service
After=network.target

[Service]
Type=simple
WorkingDirectory=$APP_DIR
EnvironmentFile=-$APP_DIR/.env
ExecStart=/usr/bin/python3 $APP_DIR/ecar_factory/app.py --host 127.0.0.1 --port 8080
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now ecar-factory
sleep 2

echo "=== 5. Проверка здоровья сервиса ==="
curl -sf http://127.0.0.1:8080/api/health && echo ""

if command -v nginx >/dev/null 2>&1; then
  echo "=== 6. Настройка Nginx ($DOMAIN) ==="
  cat >/etc/nginx/sites-available/ecar-factory <<EOF
server {
    listen 80;
    server_name $DOMAIN;

    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF
  ln -sf /etc/nginx/sites-available/ecar-factory /etc/nginx/sites-enabled/ecar-factory
  nginx -t && systemctl reload nginx
  echo "Nginx готов! Для HTTPS выполните: certbot --nginx -d $DOMAIN"
fi

echo "=== ГОТОВО: Ecar.factory запущен ==="
