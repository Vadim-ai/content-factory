"""05.11.2026: нативные баннеры (Kaiten: PNG ≤120 КБ, 3:4, ≥768×1024). Нет узла конвейера для баннеров — простой рендер по JSON-спеке.
Запуск: python3 banner.py <spec.json> <out_dir>. Спека: [{"name", "style": "bright"|"neon", "car": "<png в assets>", "brand_logo": "tenet_logo",
"head", "sub", "panel", "utp"}]. Фон — CSS-градиенты (хорошо сжимаются), авто — вырезка из assets; PNG квантуется до лимита (max_kb, по умолчанию 118)."""
import json, sys, io, html
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).parent; A = (ROOT / 'assets').as_uri(); e = html.escape
FONTCSS = (ROOT / 'fonts' / 'local.css').read_text().replace('url(f', 'url(' + (ROOT / 'fonts').as_uri() + '/f')
W, H = 768, 1024
GIFT = '<svg width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="9" width="18" height="4" rx="1"/><path d="M5 13v8h14v-8M12 9v12M12 9c-2-4-6-4-6-1.5S9 9 12 9zM12 9c2-4 6-4 6-1.5S15 9 12 9z"/></svg>'

def bright(s):
    return f"""<style>{FONTCSS}*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;height:{H}px;overflow:hidden;font-family:Manrope;color:#fff;
background:radial-gradient(ellipse 70% 40% at 50% 56%,rgba(255,236,120,.55),rgba(0,0,0,0) 70%),linear-gradient(160deg,#ff3d6e 0%,#ff5a1f 48%,#ffb200 100%)}}
.lg{{position:absolute;top:40px;left:0;right:0;text-align:center}}.lg img{{height:26px}}
.h{{position:absolute;top:100px;left:40px;right:40px;text-align:center;font-family:Unbounded;font-weight:900;font-size:56px;line-height:1.02;text-transform:uppercase;text-shadow:0 4px 0 rgba(120,20,0,.35)}}
.car{{position:absolute;left:24px;right:24px;top:330px;height:370px;display:flex;align-items:flex-end;justify-content:center}}
.car img{{max-width:100%;max-height:100%;filter:drop-shadow(0 26px 22px rgba(90,20,0,.45))}}
.p{{position:absolute;left:40px;right:40px;top:730px;padding:20px 24px;border-radius:22px;background:#fff;color:#e2331a;text-align:center;font-family:Unbounded;font-weight:800;font-size:34px;line-height:1.1;text-transform:uppercase;box-shadow:0 10px 26px rgba(120,20,0,.3)}}
.u{{position:absolute;left:40px;right:40px;top:880px;height:104px;border-radius:22px;background:#1b1446;color:#ffe14d;display:flex;align-items:center;justify-content:center;gap:18px;font-family:Unbounded;font-weight:900;font-size:38px;text-transform:uppercase}}
</style><div class="lg"><img src="{A}/{s['brand_logo']}_white.svg"></div><div class="h">{s['head']}</div>
<div class="car"><img src="{A}/{s['car']}"></div><div class="p">{s['panel']}</div><div class="u">{GIFT}<span>{e(s['utp'])}</span></div>"""

def neon(s):
    flakes = ''.join(f'<i style="left:{x}px;top:{y}px;width:{r}px;height:{r}px"></i>' for x, y, r in
                     ((60,90,6),(700,140,5),(120,300,4),(650,330,7),(40,620,5),(720,600,4),(380,60,4),(250,520,3),(560,470,4),(90,820,4),(690,800,5)))
    return f"""<style>{FONTCSS}*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;height:{H}px;overflow:hidden;font-family:Manrope;color:#fff;
background:radial-gradient(ellipse 75% 35% at 50% 62%,rgba(150,70,255,.55),rgba(0,0,0,0) 70%),radial-gradient(ellipse 60% 30% at 50% 14%,rgba(255,40,190,.35),rgba(0,0,0,0) 70%),linear-gradient(180deg,#0b0726 0%,#150b3f 55%,#07051a 100%)}}
i{{position:absolute;border-radius:50%;background:#dff4ff;box-shadow:0 0 10px 3px rgba(160,220,255,.8)}}
.lg{{position:absolute;top:34px;left:0;right:0;text-align:center}}.lg img{{height:24px}}
.n{{position:absolute;top:84px;left:0;right:0;text-align:center;font-family:Unbounded;font-weight:900;font-size:168px;line-height:1;letter-spacing:-4px;color:#fff;
text-shadow:0 0 6px #fff,0 0 18px #ff3dd8,0 0 38px #ff3dd8,0 0 70px #b026ff}}
.r{{position:absolute;top:268px;left:0;right:0;text-align:center;font-family:Unbounded;font-weight:900;font-size:52px;letter-spacing:4px;color:#7ff6ff;text-shadow:0 0 12px #2fd8ff,0 0 30px #2fd8ff;text-transform:uppercase}}
.sb{{position:absolute;top:346px;left:0;right:0;text-align:center;font-weight:800;font-size:30px;color:#fff;letter-spacing:1px}}
.ln{{position:absolute;left:-10%;width:120%;height:3px;background:linear-gradient(90deg,rgba(0,0,0,0),#ff3dd8,rgba(0,0,0,0));box-shadow:0 0 18px 4px #ff3dd8;opacity:.7}}
.car{{position:absolute;left:24px;right:24px;top:410px;height:400px;display:flex;align-items:flex-end;justify-content:center}}
.car img{{max-width:100%;max-height:100%;filter:drop-shadow(0 24px 22px rgba(0,0,0,.6))}}
.pod{{position:absolute;left:90px;right:90px;top:770px;height:70px;border-radius:50%;border:3px solid #2fd8ff;box-shadow:0 0 30px 6px rgba(47,216,255,.75),inset 0 0 24px rgba(47,216,255,.6)}}
.u{{position:absolute;left:44px;right:44px;top:876px;height:108px;border-radius:24px;border:3px solid #ff3dd8;background:rgba(30,10,60,.85);box-shadow:0 0 28px rgba(255,61,216,.8),inset 0 0 20px rgba(255,61,216,.45);
display:flex;align-items:center;justify-content:center;gap:18px;font-family:Unbounded;font-weight:900;font-size:40px;color:#fff;text-transform:uppercase}}
.u svg{{color:#7ff6ff}}
</style>{flakes}<div class="ln" style="top:250px;transform:rotate(-6deg)"></div><div class="ln" style="top:860px;transform:rotate(4deg)"></div>
<div class="lg"><img src="{A}/{s['brand_logo']}_white.svg"></div><div class="n">{e(s['head'])}</div><div class="r">{e(s['sub'])}</div><div class="sb">{e(s['panel'])}</div>
<div class="pod"></div><div class="car"><img src="{A}/{s['car']}"></div><div class="u">{GIFT}<span>{e(s['utp'])}</span></div>"""

ICO = {'bolt': '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>', 'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', 'hand': '<path d="M7 11V6a2 2 0 0 1 4 0v5M11 10V4a2 2 0 0 1 4 0v6M15 10V6a2 2 0 0 1 4 0v8a7 7 0 0 1-7 7h-1a7 7 0 0 1-6-3l-2-4a2 2 0 0 1 3-2l2 2"/>'}
def ico(k): return f'<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICO[k]}</svg>'
def editorial(s):
    """10.11 (референс Kaiten 06.11, журнальный стиль): светлая студия, огромное вертикальное слово бренда, 3 фото-плитки справа, авто крупно, модель внизу слева, строка иконок, логотип бренда внизу справа."""
    acc = s.get('acc', '#d7261e')
    tiles = ''.join(f'<div class="t" style="top:{y}px;left:{x}px;width:{w}px;height:{h}px;background-image:url({A}/{f})"></div>' for f, (x, y, w, h) in zip(s['tiles'], ((448, 36, 290, 186), (476, 232, 262, 150), (510, 392, 228, 96))))
    strip = ''.join(f'<div class="ic">{ico(k)}<span>{e(t)}</span></div>' for k, t in s['strip'])
    return f"""<style>{FONTCSS}*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;height:{H}px;overflow:hidden;font-family:Manrope;color:#1d1d1f;
background:radial-gradient(ellipse 60% 45% at 30% 30%,rgba(255,255,255,.95),rgba(255,255,255,0) 70%),linear-gradient(165deg,#f6f2ec 0%,#e7e0d6 55%,#d9d1c6 100%)}}
.vw{{position:absolute;left:-30px;top:40px;width:640px;height:640px;font-family:Unbounded;font-weight:900;font-size:190px;letter-spacing:6px;color:rgba(120,105,90,.10);writing-mode:vertical-rl;transform:rotate(180deg);line-height:1}}
.beam{{position:absolute;left:-120px;top:150px;width:700px;height:2px;background:linear-gradient(90deg,rgba(255,255,255,0),#fff,rgba(255,255,255,0));transform:rotate(-24deg);opacity:.9}}
.t{{position:absolute;border-radius:16px;background-size:cover;background-position:center;box-shadow:0 10px 24px rgba(60,40,20,.22);border:3px solid rgba(255,255,255,.85)}}
.b{{position:absolute;left:30px;top:44px;padding:12px 20px;border-radius:14px;background:{acc};color:#fff;font-family:Unbounded;font-weight:800;font-size:22px;letter-spacing:.5px;text-transform:uppercase;display:flex;gap:10px;align-items:center;box-shadow:0 8px 20px rgba(160,20,10,.3)}}
.b svg{{width:30px;height:30px}}
.car{{position:absolute;left:14px;right:14px;top:500px;height:285px;display:flex;align-items:flex-end;justify-content:center}}
.car img{{max-width:100%;max-height:100%;filter:drop-shadow(0 26px 20px rgba(60,40,20,.35))}}
.fl{{position:absolute;left:60px;right:60px;top:770px;height:26px;border-radius:50%;background:radial-gradient(ellipse at center,rgba(60,40,20,.28),rgba(0,0,0,0) 70%)}}
.br{{position:absolute;left:40px;top:806px;font-weight:800;font-size:22px;letter-spacing:9px;color:#3a3a3c}}
.m{{position:absolute;left:36px;top:828px;font-family:Unbounded;font-weight:900;font-size:76px;line-height:1;color:#2a2a2c}}
.sl{{position:absolute;left:40px;top:916px;font-weight:800;font-size:19px;letter-spacing:2px;text-transform:uppercase;color:{acc}}}
.ln{{position:absolute;left:40px;width:460px;top:946px;height:1px;background:#b9afa3}}
.st{{position:absolute;left:40px;top:958px;display:flex;gap:26px}}
.ic{{display:flex;align-items:center;gap:8px;font-weight:800;font-size:17px;text-transform:uppercase;letter-spacing:.5px;color:#3a3a3c}}.ic svg{{color:{acc}}}
.lg{{position:absolute;right:36px;bottom:40px}}.lg img{{height:22px}}
</style><div class="vw">{e(s['brand_word'])}</div><div class="beam"></div>{tiles}<div class="b">{GIFT}<span>{e(s['utp'])}</span></div>
<div class="fl"></div><div class="car"><img src="{A}/{s['car']}"></div><div class="br">{e(s['brand_word'])}</div><div class="m">{e(s['model'])}</div>
<div class="sl">{s['panel']}</div><div class="ln"></div><div class="st">{strip}</div><div class="lg"><img src="{A}/{s['brand_logo']}_dark.svg"></div>"""

def triptych(s):
    """10.11 (референс Kaiten 06.11, «Авто для вас»): тёмная гамма, бренд сверху, три высоких панели-детали (оптика, решётка, колесо — крупные кадры той же вырезки), авто крупно спереди, внизу модель, 11.11, «Распродажа», УТП."""
    acc = s.get('acc', '#ff2d55'); iw, ih = Image.open(ROOT / 'assets' / s['car']).size
    PW, PH, X0, GAP, Y0 = 220, 470, 40, 14, 74
    pans = ''
    for k, (cx, cy, z) in enumerate(s['details']):
        dw = z; dh = dw * ih / iw; l = PW / 2 - cx * dw; t = PH / 2 - cy * dh
        pans += f'<div class="pn" style="left:{X0 + k * (PW + GAP)}px"><img src="{A}/{s["car"]}" style="width:{dw:.0f}px;left:{l:.0f}px;top:{t:.0f}px"></div>'
    return f"""<style>{FONTCSS}*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;height:{H}px;overflow:hidden;font-family:Manrope;color:#fff;
background:radial-gradient(ellipse 70% 30% at 50% 74%,rgba(255,45,85,.22),rgba(0,0,0,0) 70%),radial-gradient(ellipse 80% 50% at 50% 30%,#22242a,rgba(0,0,0,0) 75%),linear-gradient(180deg,#121317 0%,#0a0a0c 100%)}}
.lg{{position:absolute;top:28px;left:0;right:0;text-align:center}}.lg img{{height:24px}}
.pn{{position:absolute;top:{Y0}px;width:{PW}px;height:{PH}px;overflow:hidden;border-radius:4px;background:linear-gradient(180deg,#2a2c33,#15161a);
-webkit-mask-image:linear-gradient(180deg,#000 55%,rgba(0,0,0,0) 100%);mask-image:linear-gradient(180deg,#000 55%,rgba(0,0,0,0) 100%)}}
.pn img{{position:absolute;max-width:none;filter:brightness(.92) contrast(1.05)}}
.car{{position:absolute;left:20px;right:20px;top:420px;height:370px;display:flex;align-items:flex-end;justify-content:center}}
.car img{{max-width:100%;max-height:100%;filter:drop-shadow(0 26px 22px rgba(0,0,0,.75))}}
.fl{{position:absolute;left:70px;right:70px;top:772px;height:30px;border-radius:50%;background:radial-gradient(ellipse at center,rgba(255,45,85,.45),rgba(0,0,0,0) 70%)}}
.md{{position:absolute;top:808px;left:0;right:0;text-align:center;font-weight:800;font-size:22px;letter-spacing:10px;color:#c9ccd3}}
.n{{position:absolute;top:836px;left:0;right:0;text-align:center;font-family:Unbounded;font-weight:900;font-size:92px;line-height:1;letter-spacing:-2px;color:#fff;text-shadow:0 5px 0 {acc}}}
.sb{{position:absolute;top:938px;left:0;right:0;text-align:center;font-weight:800;font-size:20px;letter-spacing:5px;text-transform:uppercase;color:#fff}}.sb b{{color:{acc}}}
.u{{position:absolute;left:184px;right:184px;top:970px;height:40px;border-radius:20px;background:{acc};display:flex;align-items:center;justify-content:center;gap:10px;font-family:Unbounded;font-weight:800;font-size:17px;text-transform:uppercase}}
.u svg{{width:24px;height:24px}}
</style><div class="lg"><img src="{A}/{s['brand_logo']}_white.svg"></div>{pans}<div class="fl"></div><div class="car"><img src="{A}/{s['car']}"></div>
<div class="md">{e(s['model'])}</div><div class="n">{e(s['head'])}</div><div class="sb">{e(s['sub'])} <b>·</b> {e(s['panel'])}</div><div class="u">{GIFT}<span>{e(s['utp'])}</span></div>"""

def fit(png, out, max_kb):
    """11.11 (revise «качество»): рендер ×2 (device_scale_factor) → LANCZOS до W×H; квантование libimagequant без дизеринга
    (pip imagequant) + oxipng (pip pyoxipng), подбор максимального числа цветов под лимит; без этих пакетов — прежний PIL."""
    im = Image.open(io.BytesIO(png)).convert('RGB')
    if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
    try: import imagequant, oxipng
    except Exception: imagequant = oxipng = None
    data = b''
    for colors in ((256, 224, 192, 176, 160, 144, 136, 128, 120, 112, 104, 96, 88, 80, 72, 64, 48, 32) if imagequant else (256, 192, 128, 96, 64, 48, 32)):
        b = io.BytesIO()
        if imagequant:
            imagequant.quantize_pil_image(im.convert('RGBA'), dithering_level=0.0, max_colors=colors).save(b, 'PNG')
            data = oxipng.optimize_from_memory(b.getvalue(), level=4, strip=oxipng.StripChunks.all())
        else:
            im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(b, 'PNG', optimize=True); data = b.getvalue()
        if len(data) <= max_kb * 1024: break
    Path(out).write_bytes(data); return colors, len(data)

if __name__ == '__main__':
    specs = json.load(open(sys.argv[1])); od = Path(sys.argv[2]); od.mkdir(parents=True, exist_ok=True); rep = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={'width': W, 'height': H}, device_scale_factor=2)
        for s in specs:
            f = ROOT / '_tmp_banner.html'; f.write_text('<!doctype html><meta charset="utf-8">' + ({'neon': neon, 'editorial': editorial, 'triptych': triptych}.get(s['style'], bright)(s)))
            pg.goto(f.as_uri()); pg.wait_for_load_state('networkidle'); pg.evaluate('document.fonts.ready')
            c, n = fit(pg.screenshot(type='png'), od / f"{s['name']}.png", s.get('max_kb', 118)); rep.append([s['name'], c, round(n / 1024, 1)])
        b.close()
    print(json.dumps(rep, ensure_ascii=False))
