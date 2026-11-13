#!/usr/bin/env python3
"""Загрузка слайдов заказа в S3 с докачкой — одна версия на все заказы (CPO 13.11, вместо 15 копий upload.py).

  python3 Интеграции/lib/upload.py "<папка заказа>" [--theme Светлый|Тёмный] [--budget 150] [--threads 3]

Карта «файл → ссылка» — «06 Excel/_скрипты/s3_map.json» (тёмная тема — s3_map_dark.json), тот же формат, что раньше.
Префикс в бакете — id заказа из «00 От дилера/заявка_kaiten.json» (или транслит папки), тёмная тема — подпапка dark/.
Повторный запуск докачивает только то, чего нет в карте. Печатает JSON {uploaded_now, total, left, err}.
"""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

INT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(INT))
import s3_upload as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order")
    ap.add_argument("--theme", default="Светлый")
    ap.add_argument("--budget", type=float, default=150)
    ap.add_argument("--threads", type=int, default=3)
    a = ap.parse_args()
    od = Path(a.order)
    dark = a.theme.lower().startswith("тёмн") or a.theme.lower().startswith("темн")
    z = od / "00 От дилера" / "заявка_kaiten.json"
    oid = json.loads(z.read_text(encoding="utf-8")).get("order", {}).get("id") if z.exists() else None
    pfx = (oid or S.safe(od.name)) + "/" + ("dark/" if dark else "")
    src = od / "02 Слайды" / a.theme
    if not src.is_dir():
        sys.exit(f"нет папки слайдов {src}")
    mp = od / "06 Excel" / "_скрипты" / f"s3_map{'_dark' if dark else ''}.json"
    mp.parent.mkdir(parents=True, exist_ok=True)
    m = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
    todo = sorted(str(p.relative_to(src)) for p in src.rglob("*.jpg") if str(p.relative_to(src)) not in m)
    err, n, t0 = [""], 0, time.time()

    def up(rel):
        for k in range(4):
            try:
                return rel, S.put(str(src / rel), pfx + "/".join(S.safe(p) for p in rel.split(os.sep)))
            except Exception as e:
                err[0] = str(e)[:80]
                time.sleep(2 + 3 * k)
        return rel, None

    with ThreadPoolExecutor(a.threads) as ex:
        for i in range(0, len(todo), 40):
            if time.time() - t0 > a.budget:
                break
            for rel, url in ex.map(up, todo[i:i + 40]):
                if url:
                    m[rel] = url
                    n += 1
            mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"uploaded_now": n, "total": len(m), "left": len(todo) - n, "err": err[0]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
