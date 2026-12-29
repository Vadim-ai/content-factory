---
name: ecar-factory
description: >-
  Operate, extend, test, and package the Ecar.factory AI Content Conveyor
  (Ozon & Wildberries marketplace cards and official multi-sheet Excel exports
  for new automobiles and auto parts, up to 100 SKUs, Kaiten & Yandex S3
  integrations, RUTA MCP, and HIXO static Quiz deployment). Activate this skill
  whenever a teammate asks to build or update marketplace cards, assemble HIXO
  static ZIP releases, run Ecar.factory tests, configure a new tenant, or
  troubleshoot Ozon/WB Excel templates.
---

# Ecar.factory — AI Content Conveyor Skill

Use this skill to run, test, customize, or deploy **Ecar.factory** (both the 5-step Quiz web app for **HIXO** static hosting and the full Python worker/Kaiten/S3 conveyor).

## Core Guardrails

1. **No Unapproved Auto-Runs**: Respect the root `AGENTS.md` rule — never start background schedules or push live marketplace updates without explicit user command.
2. **Scope & Limits**:
   - Categories: **Автомобили новые** (`auto_new`) and **Автозапчасти и автотовары** (`auto_parts`).
   - Batch limit: **up to 100 SKUs** per package (`1 SKU` sample for visual approval → official multi-sheet Excel export).
   - Price policy: **Always leave price columns empty** in generated Ozon and Wildberries Excel workbooks.
3. **Design Module v2.2**: Never use rigid HTML/CSS scripts to paste car cutouts onto slides. Use multimodal AI scene composition (8+ slides, 0 repeated car angles, Ozon/WB safe zones, pixel-perfect original logos via `conveyor_v2/logo_overlay.py`).

## Standard Workflows

### 1. Build & Verify the HIXO Static Quiz Release (`ecar_factory_hixo_static.zip`)
Run the packaging & validation helper script:
- Script: [build_hixo_zip.py](./scripts/build_hixo_zip.py)
- Command:
  ```bash
  python3 .agents/skills/ecar-factory/scripts/build_hixo_zip.py
  ```
- **Validation**: Confirm output prints `HIXO_RELEASE_OK`, ensuring `0` `<form>` / `<input type="file">` tags, `0` `.env*` / `.sh` / `.py` files inside the ZIP, and all 4 official `.xlsx` templates (`ozon_auto.xlsx` 12 sheets, `wb_auto.xlsx` 2 sheets, plus parts templates) are intact.

### 2. Run the Full E2E Service & Template Tests
```bash
python3 ecar_factory/test_scenarios.py
```
- **Validation**: Must report `"passed": 10, "total": 10` (auth, RBAC, IDOR 403, >100 SKU 400 block, missing-fields inline patch, 12-sheet Ozon workbook with empty price cell, and Ozon+WB ZIP).

### 3. Launch Local Dashboards
- **Ecar.factory Web Service (port 8080)**:
  ```bash
  python3 ecar_factory/app.py --host 0.0.0.0 --port 8080
  ```
- **Office Pipeline Metrics UI / macOS App (port 8787)**:
  ```bash
  python3 conveyor_v2/macos/build_mac_app.py
  ```
  (Creates native `E.Car Пульт.app` in the workspace root.)

### 4. Onboard a Teammate or New Department (White-Label)
Read [architecture-and-sharing.md](./references/architecture-and-sharing.md) for team sharing instructions, RUTA MCP setup (`.mcp.json`), and `conveyor_v2/setup_tenant.py` usage.
