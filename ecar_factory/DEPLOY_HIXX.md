# Деплой Ecar.factory на хостинг HIXX (VPS + SSL)

## Вариант 1 — через Docker (самый быстрый, 2 минуты)
```bash
git clone https://github.com/Vadim-ai/content-factory.git
cd content-factory
cp .env.example .env   # вписать KAITEN_DOMAIN, KAITEN_TOKEN, S3_* и ECAR_FACTORY_SECRET

docker build -f ecar_factory/Dockerfile -t ecar-factory .
docker run -d --name ecar-factory --restart unless-stopped \
  -p 127.0.0.1:8080:8080 \
  --env-file .env \
  -v "$(pwd)/ecar_factory/data:/app/ecar_factory/data" \
  ecar-factory
```

## Вариант 2 — напрямую через Python + systemd (без Docker)
```bash
pip3 install openpyxl
python3 ecar_factory/app.py --host 127.0.0.1 --port 8080
```

## Nginx + HTTPS (Certbot на HIXX)
```nginx
server {
    listen 80;
    server_name factory.ecar.agency;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
Затем `certbot --nginx -d factory.ecar.agency` — и сервис доступен по HTTPS с авторизацией!

## Демо-доступы после первого запуска
- **Админ:** `admin@ecar.agency` / `Admin2026!` (сменить сразу после входа)
- **Пользователь:** `kam@ecar.agency` / `Kam2026!`
