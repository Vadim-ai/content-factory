#!/usr/bin/env python3
"""Хранение заказов — фото готовых заказов живут в S3, на Маке не копятся (CPO 13.11).

  python3 Интеграции/storage_cleanup.py                 # отчёт без удаления (dry-run)
  python3 Интеграции/storage_cleanup.py --apply         # удалить
  python3 Интеграции/storage_cleanup.py --auto          # для оркестратора: не чаще раза в 7 дней, сразу --apply

Правила:
  1) «_старая версия*» в заказах — оставить только PDF (и xlsx/json/md); изображения удалить.
  2) Заказ готов (в «06 Excel» есть xlsx со ссылками S3) и не менялся N дней (по умолчанию 30):
     все ссылки на фото из Excel отвечают 200 → удалить JPG/PNG из «02 Слайды» (PDF пакета, Excel, тексты, паспорта остаются).
     Хоть одна ссылка не отвечает — заказ не трогаем, пишем в отчёт.
  Заказы, менявшиеся за последние 2 дня, не трогаем никогда (в работе).
"""
import argparse, concurrent.futures as cf, json, re, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORDERS = ROOT / "00 Заказы"
STATE = Path(__file__).resolve().parent / "state" / "storage_cleanup.json"
IMG = {".jpg", ".jpeg", ".png", ".webp"}
DAY = 86400


def newest_mtime(d):
    m = 0
    for p in d.rglob("*"):
        try:
            m = max(m, p.stat().st_mtime)
        except OSError:
            pass
    return m


def urls_from_excel(order):
    import openpyxl
    urls = set()
    for x in (order / "06 Excel").glob("*.xlsx"):
        if x.name.startswith("~"):
            continue
        try:
            wb = openpyxl.load_workbook(x, read_only=True, data_only=True)
            for ws in wb.worksheets[:1]:
                for row in ws.iter_rows(values_only=True):
                    for v in row:
                        if isinstance(v, str) and "http" in v:
                            urls.update(u for u in re.findall(r"https?://[^\s;,]+", v) if "storage" in u or "s3" in u)
        except Exception:
            continue
    return urls


def alive(u):
    try:
        req = urllib.request.Request(u, method="HEAD")
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--done-days", type=int, default=30)
    a = ap.parse_args()
    now = time.time()
    if a.auto:
        st = json.loads(STATE.read_text()) if STATE.exists() else {}
        if now - st.get("last", 0) < 7 * DAY:
            print("storage_cleanup: уже выполнялся на этой неделе")
            return
        a.apply = True
    freed, report = 0, []
    for od in sorted(p for p in ORDERS.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        age = (now - newest_mtime(od)) / DAY
        if age < 2:
            report.append(f"- {od.name}: в работе (менялся {age:.1f} дн. назад) — пропуск")
            continue
        # 1) старые версии
        old = [p for d in od.rglob("_старая версия*") if d.is_dir() for p in d.rglob("*") if p.suffix.lower() in IMG]
        if old:
            sz = sum(p.stat().st_size for p in old)
            freed += sz
            report.append(f"- {od.name}: старые версии — {len(old)} изображений, {sz / 1e6:.0f} МБ" + (" удалено" if a.apply else " к удалению"))
            if a.apply:
                for p in old:
                    p.unlink(missing_ok=True)
        # 2) готовые заказы старше N дней
        if age >= a.done_days:
            slides = [p for p in (od / "02 Слайды").rglob("*") if p.suffix.lower() in IMG] if (od / "02 Слайды").is_dir() else []
            if not slides:
                continue
            urls = urls_from_excel(od)
            if not urls:
                report.append(f"- {od.name}: {len(slides)} изображений, но ссылок S3 в Excel нет — не трогаю")
                continue
            with cf.ThreadPoolExecutor(16) as ex:
                bad = [u for u, ok in zip(urls, ex.map(alive, urls)) if not ok]
            if bad:
                report.append(f"- {od.name}: {len(bad)}/{len(urls)} ссылок S3 не отвечают — не трогаю (пример: {bad[0][-80:]})")
                continue
            sz = sum(p.stat().st_size for p in slides)
            freed += sz
            report.append(f"- {od.name}: S3 ок ({len(urls)} ссылок) — слайды {len(slides)} шт., {sz / 1e6:.0f} МБ" + (" удалено" if a.apply else " к удалению"))
            if a.apply:
                for p in slides:
                    p.unlink(missing_ok=True)
                (od / "02 Слайды" / "_фото в S3.md").write_text(
                    "Слайды заказа удалены с Мака " + time.strftime("%d.%m.%Y") + " (CPO 13.11): копии — в S3, ссылки — в «06 Excel». PDF пакета — в папке заказа.\n",
                    encoding="utf-8")
    print(f"storage_cleanup: {'удалено' if a.apply else 'можно освободить'} {freed / 1e6:.0f} МБ")
    print("\n".join(report))
    if a.apply:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps({"last": now, "freed_mb": round(freed / 1e6)}))


if __name__ == "__main__":
    main()
