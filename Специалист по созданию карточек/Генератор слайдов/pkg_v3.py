import json, os, re, html, hashlib
from PIL import Image
from playwright.sync_api import sync_playwright
e = html.escape
OUT = "/home/claude/g/out"; TH = "/home/claude/g/th"; os.makedirs(TH, exist_ok=True)
MS = json.load(open("/home/claude/g/models_v3.json"))
N = ["01A_обложка", "01B_обложка", "02_почему", "03_характеристики", "04_салон", "05_условия", "06_дилер", "07_как_купить", "08_чат"]
V = ["Светлый", "Тёмный"]

def th(p, w=380):
    q = os.path.join(TH, hashlib.md5(p.encode()).hexdigest() + ".jpg")
    if not os.path.exists(q):
        im = Image.open(p); im.thumbnail((w, w * 2)); im.save(q, quality=80)
    return "file://" + q

def pos(m):
    model, trim, mod = m["key"].split("|")
    hp = re.search(r"\((\d+) л\.с\.\)", mod).group(1); mt = "MT" in mod; awd = "4WD" in mod
    return dict(model=model, trim=trim, mod=mod, hp=hp, vol=mod.split()[0], mt=mt, awd=awd, year=m["years"])

def title(p, c):
    k = "Механика (MT)" if p["mt"] else "Робот (DCT)"
    d = "Полный привод (4WD)" if p["awd"] else "Передний привод (FWD)"
    return f'Автомобиль новый HAVAL {p["model"]} {p["vol"]} {k} {p["hp"]} л.с. {p["trim"]} {d} {p["year"]} {c}'

def img(v, m, c, n): return f'{OUT}/{v}/{m["folder"]}/{c}/{n}.jpg'

CSS = """@page{size:A4;margin:11mm 11mm}
body{font-family:Manrope,Arial,sans-serif;color:#15171c;font-size:9.5pt;line-height:1.38}
h1{font-size:21pt;margin:4px 0 2px}h2{font-size:12.5pt;margin:4px 0 5px;color:#0f7f8f}h3{font-size:10pt;margin:6px 0 3px}
.k{font-size:8.5pt;letter-spacing:2px;color:#777}.sub{color:#444}.box{background:#f4f5f8;border-radius:8px;padding:8px 12px;margin:6px 0}
table{border-collapse:collapse;width:100%;font-size:8pt}td,th{border-bottom:1px solid #ddd;padding:3px 5px;text-align:left;vertical-align:top}th{background:#eef0f5}
.g5{display:grid;grid-template-columns:repeat(5,1fr);gap:5px}.g2{display:grid;grid-template-columns:1fr 1fr;gap:10px}.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.g8{display:grid;grid-template-columns:repeat(8,1fr);gap:4px}
img{width:100%;border-radius:3px;display:block}.cap{font-size:6.8pt;color:#555;margin-top:1px}.pb{page-break-before:always}
.vl{font-weight:800;font-size:9pt;margin:5px 0 3px}"""

def build():
    n_sets = sum(len(m["colors"]) for m in MS)
    m0 = next(m for m in MS if m["key"].startswith("JOLION|Комфорт")); c0 = m0["colors"][0]["folder"]
    h = [f"<style>{CSS}</style>",
         '<div class="k">E.CAR · КОНВЕЙЕР КАРТОЧЕК · ДОРАБОТКА</div><h1>Пакет на согласование (v3.1: оригинальный логотип дилера)</h1>'
         '<div class="sub"><b>ЮМА · HAVAL · Ozon</b><br>Заказ YUMA_HAVAL_23.10.2026 · Kaiten #72426805 · 23.10.2026</div>'
         f'<div class="box"><b>Что изменилось по правкам (Екатерина Шамарина 23.10, CPO).</b> 1) Автомобиль — в верхних 2/3 слайда, инфоблоки на машину не заходят (проверено скриптом на каждом слайде: 0 пересечений). '
         '2) Два варианта дизайна с одним контентом — светлый (тёплый светло-серый фон, тёмный текст, плашки с рамкой) и тёмный. '
         '3) На обложках 01A/01B — бейдж «Дополнительное оборудование в подарок». 4) v3.1: в шапке — один оригинальный файл общего знака «Юма | HAVAL / Юг-Моторс Авто» (чёрный — светлый вариант, белый — тёмный), без отдельного логотипа HAVAL и без текстовой плашки; остальное v3 без изменений. '
         f'5) Ниже по каждой позиции — все слайды 01–08 в обоих вариантах. Тексты, названия и ТТХ — без изменений с v2 (lint_specs = 0). {len(MS)} позиций, {n_sets} наборов × 9 слайдов × 2 варианта = {n_sets*18} JPG.</div>',
         '<h2>Выберите вариант дизайна</h2><div class="g2">' + "".join(
             f'<div><div class="vl">{v}</div><div class="g2"><img src="{th(img(v, m0, c0, "01A_обложка"), 700)}"><img src="{th(img(v, m0, c0, "03_характеристики"), 700)}"></div></div>' for v in V) + "</div>"
         '<div class="box">Ответьте в задаче Kaiten: «светлый» или «тёмный» (можно разный по моделям). Если вариант не выбран — в Excel пойдёт светлый. Согласование — перенос задачи в «Согласовано» или комментарий «Согласовано, светлый/тёмный».</div>',
         '<h2>Позиции</h2><table><tr><th>Позиция</th><th>Цвета</th><th>Название Ozon (первый цвет)</th></tr>' + "".join(
             f'<tr><td>HAVAL {e(p["model"])} {e(p["trim"])}<br>{e(p["mod"])} · {p["year"]}</td><td>{e(", ".join(c["folder"].split(" — ")[0] for c in m["colors"]))}</td><td>{e(title(p, m["colors"][0]["folder"].split(" — ")[0]))}</td></tr>'
             for m in MS for p in [pos(m)]) + "</table>",
         '<h3>Подтвердить до публикации</h3><ol><li>Соответствие цветов дилера цветам бренда (как в v1/v2).</li><li>Детальные фото галереи haval.ru (слайды 02, 04) могут быть другого цвета кузова/салона; машина на 01, 03, 08 — цвет позиции.</li>'
         '<li>Подарок на обложке — формулировка «Дополнительное оборудование в подарок» без перечня и сумм (подтвердил инициатор).</li><li>Цены в Excel не ставим (решение CPO 23.10) — справочный лист «07 Цены/Цены.xlsx».</li></ol>']
    for m in MS:
        p = pos(m); c = m["colors"][0]["folder"]
        h.append(f'<div class="pb"></div><h2>HAVAL {e(p["model"])} {e(p["trim"])} · {e(p["mod"])} · {p["year"]} — {e(c)}</h2>')
        for v in V:
            h.append(f'<div class="vl">{v}</div><div class="g5">' + "".join(f'<div><img src="{th(img(v, m, c, n))}"><div class="cap">{n}</div></div>' for n in N) + "</div>")
        if len(m["colors"]) > 1:
            h.append('<div class="vl">Другие цвета позиции — обложки (светлый / тёмный)</div><div class="g8">' + "".join(
                f'<div><img src="{th(img(v, m, cc["folder"], "01A_обложка"), 260)}"><div class="cap">{e(cc["folder"].split(" — ")[0])} · {v[:4]}</div></div>'
                for cc in m["colors"][1:] for v in V) + "</div>")
        h.append('<div class="box">' + "<br>".join(e(title(p, cc["folder"].split(" — ")[0])) for cc in m["colors"]) + "</div>")
    return '<html><head><meta charset="utf-8"></head><body>' + "".join(h) + "</body></html>"

if __name__ == "__main__":
    f = "/home/claude/g/_pkg.html"; open(f, "w").write(build())
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(); pg.goto("file://" + f); pg.wait_for_load_state("networkidle")
        pg.pdf(path="/home/claude/g/Пакет на согласование.pdf", format="A4", print_background=True); b.close()
    print("ok", os.path.getsize("/home/claude/g/Пакет на согласование.pdf"))
