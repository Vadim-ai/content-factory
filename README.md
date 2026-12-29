# Ecar.factory — AI Content Conveyor (Ozon & Wildberries)

Enterprise-конвейер карточек и официальных выгрузок Excel для **новых автомобилей** и **автозапчастей** (до 100 SKU на пакет) от **Ecar.agency**.

## Быстрый старт для команды

1. Клонируйте репозиторий и создайте `.env`:
   ```bash
   git clone https://github.com/Vadim-ai/content-factory.git
   cd content-factory
   cp .env.example .env
   ```
2. Откройте папку в **Antigravity** — проектный скилл **`ecar-factory`** (`.agents/skills/ecar-factory/SKILL.md`) и **RUTA MCP** (`.mcp.json`) подключатся автоматически.

## Основные команды

- **Собрать чистый статический архив 5-шагового квиза для публикации на HIXO:**
  ```bash
  python3 .agents/skills/ecar-factory/scripts/build_hixo_zip.py
  ```
  Готовый файл: `ecar_factory_hixo_static.zip` (0 предупреждений HIXO, официальный 12-листовый шаблон Ozon и 2-листовый WB прямо в браузере, пустые поля цены, подсветка незаполненных характеристик).

- **Прогнать автотесты сервиса (10 E2E-сценариев):**
  ```bash
  python3 ecar_factory/test_scenarios.py
  ```

- **Собрать нативное macOS-приложение офисного пульта (`E.Car Пульт.app`):**
  ```bash
  python3 conveyor_v2/macos/build_mac_app.py
  ```

## Документация
- [Архитектура конвейера v2.2 (Модуль Дизайн)](Документация%20по%20проекту/Архитектура%20конвейера%20v2.md)
- [Промпт оркестратора v2](Документация%20по%20проекту/Промпт%20оркестратора%20v2.md)
- [Инструкция для KAM](Документация%20по%20проекту/Инструкция%20для%20KAM.md)
- [Распространение в команде и White-Label передача](Документация%20по%20проекту/Распространение%20и%20передача%20конвейера.md)
- [Скилл `ecar-factory` и шпаргалка для коллег](.agents/skills/ecar-factory/references/architecture-and-sharing.md)
