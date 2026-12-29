# Архитектура Ecar.factory и передача скилла коллегам

## 1. Как коллегам подключить проект и скилл `ecar-factory`

Скилл упакован по стандарту Antigravity в папке репозитория `.agents/skills/ecar-factory/`.

### Способ А — Вместе с проектом через GitHub (рекомендуется, 1 минута)
1. Коллега клонирует репозиторий:
   ```bash
   git clone https://github.com/Vadim-ai/content-factory.git
   cd content-factory
   cp .env.example .env
   ```
2. Открывает папку `content-factory` в Antigravity:
   - Скилл **`ecar-factory`** подхватывается автоматически из `.agents/skills/ecar-factory/SKILL.md`.
   - MCP-сервер **RUTA** подхватывается автоматически из `.mcp.json` (`npx -y ruta-dev mcp`).

### Способ Б — Установка скилла глобально (чтобы работал в любых чатах на Маке коллеги)
Скопировать папку скилла в глобальный каталог Antigravity:
```bash
mkdir -p ~/.gemini/config/skills
cp -R .agents/skills/ecar-factory ~/.gemini/config/skills/ecar-factory
```

---

## 2. Из чего состоит проект

| Модуль | Путь | Назначение |
|---|---|---|
| **Квиз-приложение для HIXO (статика)** | `ecar_factory/hixo/` | 5-шаговый квиз в цветах Ecar.agency (фиолетовый + жёлтый, Apple-типографика). Работает на статическом хостинге HIXO без Python-сервера: парсит до 100 SKU, подсвечивает пустые поля и собирает 12-листовый Ozon `.xlsx` / 2-листовый WB `.xlsx` прямо в браузере. |
| **Сборщик ZIP для HIXO** | `.agents/skills/ecar-factory/scripts/build_hixo_zip.py` | Генерирует `ecar_factory_hixo_static.zip` без `.env*`, `.sh` и `<form>`, чтобы HIXO публиковал сайт с 0 предупреждений. |
| **Серверный движок Enterprise** | `ecar_factory/app.py`, `ecar_factory/engine.py` | Python-сервер с SQLite, фоновым воркером, созданием карточек `[Ecar.factory]` в Kaiten `#1964176` и рекурсией `learn.py`. |
| **Пульт для macOS** | `conveyor_v2/macos/build_mac_app.py` | Собирает нативное приложение `E.Car Пульт.app` с метриками узлов `0–11` и контролёров `2.1, 3.1, 6.1, 7.1, 9`. |
| **Документация и промпты** | `Документация по проекту/` | Архитектура v2.2 (Модуль Дизайн), актуальный промпт оркестратора, 1-страничный PDF инструкции для KAM. |
