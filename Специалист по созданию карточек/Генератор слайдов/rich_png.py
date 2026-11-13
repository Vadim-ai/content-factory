"""05.11.2026 (Акос Челны, Rich PNG): 3 блока на модель — о бренде, о модели (на примере одной позиции, ТТХ только этой позиции), УТП дилера.
Сдержанный стиль tenet.ru: белый/чёрный, тонкие линии, Manrope. 1440×1800 PNG. Запуск: python3 rich_png.py <rich_spec.json> <out_dir>.
Спека: {"brand": {"logo", "title", "lead", "facts": [[h, t]], "photo"}, "utp": {"title", "items": [[icon, h, t]]}, "models": [{"name", "pos", "car", "specs", "why", "photo"}]}"""
import json, sys, html
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).parent; A = (ROOT / 'assets').as_uri(); e = html.escape
sys.path.insert(0, str(ROOT)); from slides_v3 import ICONS
FONTCSS = (ROOT / 'fonts' / 'local.css').read_text().replace('url(f', 'url(' + (ROOT / 'fonts').as_uri() + '/f')
W, H = 1440, 1800
def ic(n, s=84): return f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">{ICONS[n]}</svg>'
CSS = FONTCSS + f"""*{{margin:0;padding:0;box-sizing:border-box}}body{{width:{W}px;height:{H}px;overflow:hidden;background:#fff;color:#111;font-family:Manrope}}
.k{{position:absolute;left:96px;top:96px;font-size:22px;font-weight:700;letter-spacing:6px;text-transform:uppercase;color:#777}}
.t{{position:absolute;left:96px;right:96px;top:140px;font-weight:800;font-size:76px;line-height:1.05;letter-spacing:-1px}}
.l{{position:absolute;left:96px;right:96px;font-size:30px;line-height:1.45;color:#333;font-weight:500}}
.ph{{position:absolute;left:96px;right:96px;border-radius:6px;background-size:cover;background-position:center}}
.fx{{position:absolute;left:96px;right:96px;display:grid;gap:0;border-top:1.5px solid #111}}
.fx div{{padding:28px 0;border-bottom:1px solid #d7d7d7;display:grid;grid-template-columns:360px 1fr;gap:30px;font-size:28px;line-height:1.35}}
.fx b{{font-weight:800}}.fx span{{color:#333}}
.car{{position:absolute;left:96px;right:96px;top:300px;height:560px;display:flex;align-items:flex-end;justify-content:center}}
.car img{{max-width:100%;max-height:100%;filter:drop-shadow(0 24px 20px rgba(0,0,0,.18))}}
.ut{{position:absolute;left:96px;right:96px;top:330px;display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:1.5px solid #111}}
.ut div{{padding:56px 40px 56px 0;border-bottom:1px solid #d7d7d7;min-height:560px;display:flex;flex-direction:column;justify-content:center}}.ut div:nth-child(odd){{border-right:1px solid #d7d7d7}}.ut div:nth-child(even){{padding-left:48px}}
.ut b{{display:block;font-weight:800;font-size:50px;margin:34px 0 18px}}.ut span{{font-size:32px;line-height:1.4;color:#333}}
.ft{{position:absolute;left:96px;right:96px;bottom:80px;display:flex;justify-content:space-between;align-items:center;border-top:1px solid #d7d7d7;padding-top:30px;font-size:24px;color:#555}}
.ft img{{height:22px}}"""
def page(body): return f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>{body}'
def brand(b, logo):
    fx = ''.join(f'<div><b>{e(h)}</b><span>{e(t)}</span></div>' for h, t in b['facts'])
    return page(f'<div class="k">О бренде</div><div class="t">{b["title"]}</div><div class="l" style="top:330px">{e(b["lead"])}</div>'
                f'<div class="ph" style="top:560px;height:560px;background-image:url({A}/{b["photo"]})"></div><div class="fx" style="top:1180px">{fx}</div>'
                f'<div class="ft"><img src="{A}/{logo}_dark.svg"><span>tenet</span></div>'.replace('<span>tenet</span>', ''))
def model(m, logo):
    fx = ''.join(f'<div><b>{e(h)}</b><span>{e(t)}</span></div>' for h, t in m['specs'][:6])
    wy = ' · '.join(e(w) for w in m['why'][:3])
    return page(f'<div class="k">О модели</div><div class="t">{e(m["name"])}</div><div class="l" style="top:232px;font-size:26px;color:#666">{e(m["pos"])}</div>'
                f'<div class="car"><img src="{A}/{m["car"]}"></div><div class="fx" style="top:910px">{fx}</div>'
                f'<div class="l" style="top:1500px;font-weight:700;color:#111">{wy}</div><div class="ft"><img src="{A}/{logo}_dark.svg"><span></span></div>')
def utp(u, logo):
    it = ''.join(f'<div>{ic(i)}<b>{e(h)}</b><span>{e(t)}</span></div>' for i, h, t in u['items'])
    return page(f'<div class="k">Почему у нас</div><div class="t">{u["title"]}</div><div class="ut">{it}</div><div class="ft"><img src="{A}/{logo}_dark.svg"><span>{e(u.get("foot", ""))}</span></div>')
if __name__ == '__main__':
    s = json.load(open(sys.argv[1])); od = Path(sys.argv[2]); logo = s.get('logo', 'tenet_logo'); rep = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={'width': W, 'height': H})
        for m in s['models']:
            d = od / m['name']; d.mkdir(parents=True, exist_ok=True)
            for n, h in (('1 О бренде', brand(s['brand'], logo)), ('2 О модели', model(m, logo)), ('3 УТП', utp(s['utp'], logo))):
                f = ROOT / '_tmp_rich.html'; f.write_text(h); pg.goto(f.as_uri()); pg.wait_for_load_state('networkidle'); pg.evaluate('document.fonts.ready')
                o = d / f'{n}.png'; pg.screenshot(path=str(o)); rep.append([m['name'], n, round(o.stat().st_size / 1048576, 2)])
        b.close()
    print(json.dumps(rep, ensure_ascii=False))
