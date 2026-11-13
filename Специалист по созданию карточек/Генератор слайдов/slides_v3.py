"""Слайды v3 (решение CPO 23.10.2026, правки ЮМА): авто в верхних 2/3 (y <= 965), инфоблоки только над авто
или в нижней трети; две темы — светлая (немаркий тёплый серый) и тёмная, один контент; бейдж подарка на 01;
логотип дилера (из вложения Kaiten) и логотип бренда (офсайт) в шапке. Проверка пересечений — check() после рендера.
Запуск: python3 slides_v3.py <out> <models.json> [светлый,тёмный]"""
import os
import json, os, sys, html, re
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
AD = ROOT / 'assets'; A = AD.as_uri()
FONTCSS = (ROOT / 'fonts' / 'local.css').read_text().replace('url(f', 'url(' + (ROOT / 'fonts').as_uri() + '/f')
e = html.escape
W, H, CAR_MAX = 1086, 1448, 965
GIFT = 'Дополнительное оборудование в подарок'

ICONS = {
 'box': '<path d="M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8"/>',
 'percent': '<circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6"/><circle cx="9.5" cy="9.5" r=".8"/><circle cx="14.5" cy="14.5" r=".8"/>',
 'chat': '<path d="M4 5h16v11H8l-4 4z"/><path d="M8 9h8M8 12h5"/>',
 'swap': '<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
 'star': '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
 'key': '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
 'shield': '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
 'truck': '<path d="M2 6h11v10H2zM13 10h4l3 3v3h-7z"/><circle cx="6" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>',
 'gift': '<rect x="3" y="9" width="18" height="4" rx="1"/><path d="M5 13v8h14v-8M12 9v12M12 9c-2-4-6-4-6-1.5S9 9 12 9zM12 9c2-4 6-4 6-1.5S15 9 12 9z"/>',
}
def icon(n, s=34):
    return f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[n]}</svg>'

def _lum(h):
    h = h.lstrip('#'); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True); return (la + .05) / (lb + .05)
def darken(h, bg, need=4.6):
    h = h.lstrip('#'); c = [int(h[i:i+2], 16) for i in (0, 2, 4)]
    while contrast('#%02x%02x%02x' % tuple(c), bg) < need: c = [int(x * .93) for x in c]
    return '#%02x%02x%02x' % tuple(c)

def theme(base, variant):
    acc = base['acc']
    if variant == 'тёмный':
        return dict(name='тёмный', bg='#0c0d10', grad='linear-gradient(180deg,#17181c 0%,#0b0c0f 100%)', fg='#ffffff', mut='#d4d6da',
                    panel='rgba(22,24,30,.92)', line='rgba(255,255,255,.16)', shadow='none', acc=acc, acc_t=acc,
                    onacc=base.get('onacc', '#0b0c0f'), glow=base['glow'], carsh='drop-shadow(0 28px 30px rgba(0,0,0,.6))',
                    floor='rgba(0,0,0,.55)', logo='white') | base.get('over_dark', {})  # 02.11 (Автокласс): тема дилера поверх базовой, без over_* — как было
    bg = '#EFECE6'
    return dict(name='светлый', bg=bg, grad='linear-gradient(180deg,#F2F0EB 0%,#E9E6DF 100%)', fg='#1C1F24', mut='#3E434B',
                panel='#FFFFFF', line='#D3CDC2', shadow='0 4px 14px rgba(60,50,30,.10)', acc=acc, acc_t=darken(acc, '#FFFFFF'),
                onacc='#1C1F24' if contrast('#1C1F24', acc) >= 4.5 else '#FFFFFF', glow='rgba(255,255,255,.85)',
                carsh='drop-shadow(0 22px 18px rgba(60,50,35,.28))', floor='rgba(70,60,45,.22)', logo='dark') | base.get('over_light', {})

def css(t):
    scene = t.get('scene_bg')
    ov = '' if t.get('scene_overlay') is False else "linear-gradient(180deg,rgba(12,14,18,.20),rgba(12,14,18,.34)),"  # 11.11 (ААА revise v2): фон цвета без затемнения
    scene_css = (f"background-image:{ov}url('{scene}');"
                 "background-size:cover;background-position:center;background-repeat:no-repeat;" if scene else '')
    return FONTCSS + f"""
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;height:{H}px;overflow:hidden;background:{t['bg']};font-family:Manrope,sans-serif;color:{t['fg']}}}
.s{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:{t['grad']};{scene_css}}}
.hdr{{position:absolute;left:56px;right:56px;top:36px;height:96px;display:flex;justify-content:space-between;align-items:center;z-index:5}}
.hdr .bl{{height:26px}}
.dealer{{border:2px solid {t['line']};border-radius:14px;padding:10px 18px;background:{t['panel']};box-shadow:{t['shadow']};display:flex;align-items:center}}
.dealer img{{height:66px;display:block}}
.lab{{font-weight:800;font-size:21px;letter-spacing:5px;color:{t['acc_t']};text-transform:uppercase}}
h1{{font-family:Unbounded;font-weight:800;text-transform:uppercase;line-height:1.04;letter-spacing:.5px}}
.top{{position:absolute;left:56px;right:56px;top:156px;z-index:4}}
.top h1{{font-size:50px;margin-top:12px}}
.glow{{position:absolute;left:-10%;right:-10%;height:560px;background:radial-gradient(ellipse at center,{t['glow']} 0%,rgba(0,0,0,0) 65%);z-index:1}}
.car{{position:absolute;z-index:3;filter:{t['carsh']}}}
.floor{{position:absolute;z-index:2;height:44px;border-radius:50%;background:radial-gradient(ellipse at center,{t['floor']} 0%,rgba(0,0,0,0) 70%)}}
.panel{{background:{t['panel']};border:1.5px solid {t['line']};border-radius:16px;box-shadow:{t['shadow']}}}
.zone{{position:absolute;left:56px;right:56px;z-index:5}}
.tiles{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
.tile{{padding:11px 22px}}
.tile b{{display:block;font-family:Unbounded;font-size:28px;color:{t['acc_t']};margin-bottom:2px}}
.tile span{{font-size:21px;font-weight:700;color:{t['mut']}}}
.badge{{display:flex;align-items:center;gap:16px;height:68px;padding:0 24px;border-radius:16px;border:2px solid {t['acc']};background:{t['panel']};box-shadow:{t['shadow']};color:{t['fg']};font-weight:800;font-size:24px;text-transform:uppercase;letter-spacing:.5px}}
.badge svg{{color:{t['acc_t']};flex:none}}
.bar{{position:absolute;left:56px;right:56px;bottom:40px;height:92px;display:flex;gap:14px;z-index:6}}
.bar div{{flex:1;display:flex;align-items:center;gap:12px;padding:0 16px;font-weight:800;font-size:20px;line-height:1.12;text-transform:uppercase;color:{t['fg']}}}
.bar div svg{{color:{t['acc_t']};flex:none}}
.bar div.c{{background:{t['acc']};color:{t['onacc']};border-color:{t['acc']}}}
.bar div.c svg{{color:{t['onacc']}}}
.big{{display:flex;align-items:center;gap:30px;padding:18px 28px}}
.big .n{{font-family:Unbounded;font-weight:800;font-size:132px;line-height:.9;color:{t['acc_t']};letter-spacing:-3px;white-space:nowrap}}
.big .n small{{font-size:36px;letter-spacing:0;margin-left:8px}}
.big h1{{font-size:30px;line-height:1.15}}
.grid{{position:absolute;left:56px;right:56px;top:350px;bottom:156px;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:16px;z-index:4}}
.ph{{display:flex;flex-direction:column;overflow:hidden}}
.ph .im{{flex:1;background-size:cover;background-position:center;border-radius:14px 14px 0 0}}
.ph .cap{{padding:14px 20px 16px}}
.ph .cap b{{display:block;font-weight:800;font-size:23px;text-transform:uppercase}}
.ph .cap span{{font-size:20px;color:{t['mut']};font-weight:600}}
.tbl{{padding:4px 28px}}
.tbl div{{display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid {t['line']};font-size:21px}}
.tbl div:last-child{{border:none}}
.tbl span{{color:{t['mut']};font-weight:600}}.tbl b{{font-weight:800;text-align:right}}
.photo{{position:absolute;left:56px;right:56px;border-radius:18px;background-size:cover;background-position:center;z-index:3}}
ul.bl2{{list-style:none;padding:14px 28px}}
ul.bl2 li{{font-size:22px;font-weight:700;padding:9px 0 9px 28px;position:relative;border-bottom:1px solid {t['line']}}}
ul.bl2 li:last-child{{border:none}}
ul.bl2 li:before{{content:"";position:absolute;left:0;top:20px;width:12px;height:12px;border-radius:3px;background:{t['acc']}}}
.cards{{position:absolute;left:56px;right:56px;top:440px;bottom:156px;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:16px;z-index:4}}
.card{{padding:36px 28px}}
.card .i{{color:{t['acc_t']};margin-bottom:24px}}
.card b{{display:block;font-weight:800;font-size:23px;text-transform:uppercase;margin-bottom:10px;line-height:1.2}}
.card span{{font-size:21px;color:{t['mut']};font-weight:600;line-height:1.35}}
.steps{{position:absolute;left:56px;right:56px;top:440px;bottom:156px;display:flex;flex-direction:column;gap:16px;z-index:4}}
.step{{flex:1;display:flex;align-items:center;gap:28px;padding:0 28px;font-size:24px;font-weight:700}}
.step i{{font-style:normal;width:64px;height:64px;border-radius:50%;background:{t['acc']};color:{t['onacc']};display:flex;align-items:center;justify-content:center;font-family:Unbounded;font-size:28px;font-weight:800;flex:none}}
.cta{{height:104px;border-radius:16px;background:{t['acc']};color:{t['onacc']};display:flex;align-items:center;gap:18px;padding:0 34px;font-weight:800;font-size:24px;text-transform:uppercase}}
.txt{{font-size:25px;font-weight:600;color:{t['mut']};line-height:1.35}}
/* v4 (29.10, бенчмарки Ozon TENET T7 / Dongfeng Mage): углы верхних 18% свободны под плашки Ozon («Похожие» слева, бейджи справа) */
.hdr.c{{left:56px;right:auto;max-width:584px;top:140px;height:84px;justify-content:flex-start;gap:14px}}
.hdr.c .dealer{{padding:8px 14px}}.hdr.c .dealer img{{height:52px}}.hdr.c .bl{{height:22px}}.hdr.c>div{{gap:10px!important}}
.hdr.cs{{left:293px;right:435px;top:16px;height:auto;flex-direction:column;justify-content:flex-start;align-items:center;gap:6px}}
.hdr.cs img{{max-width:358px}}.hdr.cs .dealer{{padding:6px 12px}}.hdr.cs .dealer img{{height:46px}}.hdr.cs .bl{{height:20px}}
.top.c{{left:56px;right:56px;top:262px}}
.top.c .a{{color:{t['acc_t']}}}
.spl{{font-size:24px;font-weight:700;color:{t['mut']};margin-top:10px}}
.strip{{position:absolute;left:0;right:0;bottom:112px;height:128px;display:flex;z-index:6;background:{t['panel']};border-top:1.5px solid {t['line']}}}
.strip div{{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;text-align:center;border-right:1.5px solid {t['line']};padding:0 8px}}
.strip div:last-child{{border-right:none}}
.strip svg{{color:{t['acc_t']}}}
.strip b{{font-weight:800;font-size:20px;text-transform:uppercase;line-height:1.1}}
.strip span{{font-size:16px;font-weight:600;color:{t['mut']};line-height:1.15}}
.ctab{{position:absolute;left:0;right:0;bottom:0;height:112px;z-index:6;background:{t['acc']};color:{t['onacc']};display:flex;align-items:center;justify-content:center;gap:18px;font-weight:800;font-size:29px}}
.nl{{position:absolute;left:-20%;width:140%;height:3px;z-index:1;background:linear-gradient(90deg,rgba(0,0,0,0),{t['acc']},rgba(0,0,0,0));box-shadow:0 0 22px 5px {t['acc']};opacity:.55}}
"""

SIZES = {}
def car(src, box, t, photo=False, pos='center'):
    """Авто вписано в box=(x0,y0,x1,y1), прижато к низу box; box целиком в верхних 2/3.
    photo=True (26.10, Sollers): фото авто дилера без вырезки — скруглённое фото на весь box (тот же класс car для CHECK_JS)."""
    x0, y0, x1, y1 = box; assert y1 <= CAR_MAX
    if photo:
        return (f'<img class="car" src="{A}/{src}" style="left:{x0}px;top:{y0}px;width:{x1-x0}px;height:{y1-y0}px;'
                f'object-fit:{"contain" if photo == "contain" else "cover"};object-position:{pos};border-radius:18px;filter:none;box-shadow:{"none" if photo == "contain" else t["shadow"]}">')  # 28.10 (Sollers v2): photo="contain" — фото целиком, без кадрирования
    if src not in SIZES: SIZES[src] = Image.open(AD / src).size
    iw, ih = SIZES[src]; k = min((x1 - x0) / iw, (y1 - y0) / ih); w, h = int(iw * k), int(ih * k)
    l = x0 + ((x1 - x0) - w) // 2; tp = y1 - h
    return (f'<div class="floor" style="left:{l + w*0.06:.0f}px;width:{w*0.88:.0f}px;top:{y1-26}px"></div>'
            f'<img class="car" src="{A}/{src}" style="width:{w}px;height:{h}px;left:{l}px;top:{tp}px">')

def hdr(m, t, cover=False):
    h = _hdr(m, t)
    if m.get('layout') in ('v4', 'promo'):  # безопасные зоны Ozon: «Похожие» слева сверху (≤27% ширины, ≤9% высоты), бейджи справа (≥60% ширины, ≤18% высоты)
        # обложка — ряд слева под «Похожие» (y 140–224); остальные — колонка в свободной полосе 27–60% ширины
        h = h.replace('<div class="hdr">', '<div class="hdr c">' if cover else '<div class="hdr cs">', 1)
        if '<img class="bl"' in h and not m.get('no_dealer'):
            i0 = h.index('<img class="bl"'); i1 = h.index('>', i0) + 1; bl = h[i0:i1]; h = h[:i0] + h[i1:]
            h = h[:-len('</div>')] + bl + '</div>'
    return h

def _hdr(m, t):
    dl = m.get('dealer_logo')
    if m.get('no_dealer'):  # 28.10 (базовые карточки): без дилера — только логотип бренда файлом
        blh = f' style="height:{m["brand_logo_h"]}px"' if m.get('brand_logo_h') else ''
        return f'<div class="hdr"><img class="bl" src="{A}/{m["brand_logo"]}_{"dark" if t["logo"]=="dark" else "white"}.svg"{blh}></div>'
    if dl and m.get('dealer_logo_combined'):  # общий знак дилер+бренд (v3.1, правило 6): один логотип файлом, без логотипа бренда и плашки
        return f'<div class="hdr"><img src="{A}/{dl}_{t["logo"]}.png" style="height:92px"></div>'
    dlh = f' style="height:{m["dealer_logo_h"]}px"' if m.get('dealer_logo_h') else ''  # 28.10 (Агат): размеры логотипов дилера/бренда из models.json
    d = f'<img src="{A}/{dl}_{t["logo"]}.png"{dlh}>' if dl else f'<b style="font-family:Unbounded;font-size:24px">{e(m["dealer"])}</b>'
    if m.get('dealer_status') and m.get('dealer_status_sep'):  # 28.10 (GAC v2): статус дилера — отдельный элемент рядом с логотипом
        blh = f' style="height:{m["brand_logo_h"]}px"' if m.get('brand_logo_h') else ''
        return (f'<div class="hdr"><img class="bl" src="{A}/{m["brand_logo"]}_{"dark" if t["logo"]=="dark" else "white"}.svg"{blh}><div style="display:flex;gap:12px;align-items:stretch">'
                f'<div class="dealer" style="font-weight:800;font-size:17px;line-height:1.15;color:{t["fg"]}">{m["dealer_status"]}</div><div class="dealer">{d}</div></div></div>')
    if m.get('dealer_status'):  # 26.10.2026 (GAC, требование импортера): статус «Официальный дилер …» рядом с логотипом дилера
        d = d.replace('<img ', '<img style="height:44px" ', 1) + f'<span style="margin-left:14px;font-weight:800;font-size:17px;line-height:1.15;color:{t["fg"]}">{m["dealer_status"]}</span>'
    blh = f' style="height:{m["brand_logo_h"]}px"' if m.get('brand_logo_h') else ''
    dc = 'dealer' if m.get('dealer_panel', True) else 'dealer" style="border:none;background:none;box-shadow:none;padding:0'
    return f'<div class="hdr"><img class="bl" src="{A}/{m["brand_logo"]}_{"dark" if t["logo"]=="dark" else "white"}.svg"{blh}><div class="{dc}">{d}</div></div>'

def bar(m=None):
    st = 'Новые авто<br>под заказ' if m is not None and m.get('in_stock') is False else 'Новые авто<br>в наличии'
    return (f'<div class="bar"><div class="panel">{icon("box",30)}<span>{st}</span></div>'
            f'<div class="panel">{icon("percent",30)}<span>Автокредит<br>и трейд-ин</span></div>'
            f'<div class="panel c">{icon("chat",30)}<span>{(m or {}).get("bar_chat") or "Вопросы —<br>в чат"}</span></div></div>')

def v4_title(m):
    bw, ti = m.get('brand_word', ''), m['title']
    if bw and ti.startswith(bw + ' '): return f'{e(bw)} <span class="a">{e(ti[len(bw)+1:])}</span>'
    return e(ti)

def v4_strip(m, t):
    st = ('box', 'Новые авто', 'под заказ' if m.get('in_stock') is False else 'в наличии')
    cols = [st, ('percent', 'Автокредит', 'и трейд-ин'), ('truck', 'Доставка', 'условия — в чате')]
    if m.get('gift'): cols.append(('gift', 'Подарок', 'доп. оборудование'))
    elif m.get('warranty_short'): cols.append(('shield', 'Гарантия', m['warranty_short'].split('·')[0].strip()))
    nl = ''
    if t['name'] == 'тёмный' and m.get('bg_fx', 'neon') == 'neon':
        nl = ''.join(f'<div class="nl" style="top:{y}px;transform:rotate({r}deg)"></div>' for y, r in ((300, -14), (540, 11), (880, -7)))
    cells = ''.join(f'<div>{icon(i, 34)}<b>{e(a)}</b><span>{e(b)}</span></div>' for i, a, b in cols)
    cta = e(m.get('cta_cover') or 'Консультация в чате с продавцом')
    return nl + f'<div class="strip">{cells}</div><div class="ctab">{icon("chat", 40)}<span>{cta}</span></div>'

def v4_cover(m, col, t, kind):
    sp = f'<div class="spl">{e(m["spec_line"])}</div>' if m.get('spec_line') else ''
    if kind == 'A':
        tiles = ''.join(f'<div class="tile panel"><b>{e(a)}</b><span>{e(b)}</span></div>' for a, b in m['tiles'][:2])
        g = gift(m)  # 02.11 (EXPOCAR): бейдж подарка/УТП и в макете v4, если задан
        mid = f'<div class="zone" style="top:985px"><div class="tiles">{tiles}</div>' + (f'<div style="margin-top:12px">{g}</div>' if g else '') + '</div>'
        box = (40, 430, 1046, 955); gl = 440
    else:
        bg = m['big']
        mid = (f'<div class="zone" style="top:985px"><div class="big panel" style="padding:10px 28px"><div class="n" style="font-size:96px">{e(bg[0])}<small>{e(bg[1])}</small></div>'
               f'<h1 style="font-size:24px">{e(bg[2])}</h1></div></div>')
        box = (20, 420, 1066, 955); gl = 420
    if col.get('photo'): box = (56, 400, 1030, 950)
    body = (f'<div class="glow" style="top:{gl}px"></div>{hdr(m, t, True)}'
            f'<div class="top c"><div class="lab">{e(m["label"])}</div><h1 style="font-size:66px">{v4_title(m)}</h1>{sp}</div>'
            + car(col['img'], box, t, col.get('photo'), col.get('pos', 'center')) + mid + v4_strip(m, t))
    return page(t, body)

def promo_css(t, pr=None):
    dk = t['name'] == 'тёмный'; pr = pr or {}
    N = pr.get('neon_rgb', '61,139,255'); B1 = pr.get('bg_dark', ('#060b22', '#0a1638', '#050817')); G1 = pr.get('glow_rgb', '40,110,255' if dk else '60,130,255')  # 02.11: палитра промо из m['promo'] (по умолчанию синяя, как Гедон)
    B2 = pr.get('bg_light', ('#f4f8ff', '#e3ecff', '#d9e5ff')); PN = pr.get('panel_rgb', '8,20,60'); SH = pr.get('shadow_rgb', '10,30,90')
    bg = (f'radial-gradient(ellipse 70% 45% at 50% 58%,rgba({G1},.55),rgba(5,10,31,0) 70%),linear-gradient(180deg,{B1[0]} 0%,{B1[1]} 55%,{B1[2]} 100%)' if dk else
          f'radial-gradient(ellipse 70% 45% at 50% 58%,rgba({G1},.35),rgba(234,241,255,0) 70%),linear-gradient(180deg,{B2[0]} 0%,{B2[1]} 60%,{B2[2]} 100%)')
    fg = '#ffffff' if dk else pr.get('fg_light', '#0b1a44'); neon = pr.get('neon', '#3d8bff'); cy = pr.get('cy_dark', '#7fd3ff') if dk else pr.get('cy_light', '#1f5fff')
    hg = f"linear-gradient(180deg,#ffffff 30%,{pr.get('hg_dark', '#7fb6ff')} 100%)" if dk else f"linear-gradient(180deg,{pr.get('fg_light', '#0b1a44')} 30%,{pr.get('cy_light', '#1f5fff')} 100%)"
    return f"""<style>
.s{{background:{bg}!important}}
.pb{{position:absolute;z-index:1;height:4px;border-radius:4px;background:linear-gradient(90deg,rgba({N},0),{neon},rgba({N},0));box-shadow:0 0 26px 6px {neon};opacity:{'.75' if dk else '.45'}}}
.pf{{position:absolute;left:0;right:0;top:880px;height:300px;z-index:1;background:repeating-linear-gradient(90deg,rgba({N},{'.18' if dk else '.12'}) 0 2px,transparent 2px 90px);transform:perspective(500px) rotateX(62deg);transform-origin:top}}
.ph1{{position:absolute;left:48px;right:48px;top:236px;z-index:4;text-align:center}}
.ph1 .k{{font-family:Unbounded;font-weight:900;font-style:italic;font-size:{{K}}px;line-height:.95;letter-spacing:-2px;background:{hg};-webkit-background-clip:text;color:transparent;filter:drop-shadow(0 0 18px rgba({N},.75)) drop-shadow(0 6px 0 rgba({SH},{'.9' if dk else '.25'}))}}
.ph1 .u{{display:inline-block;margin-top:14px;font-family:Unbounded;font-weight:800;font-style:italic;font-size:34px;color:{fg};letter-spacing:1px;text-shadow:0 0 16px rgba({N},.8)}}
.pp{{position:absolute;left:64px;right:64px;z-index:4;display:flex;align-items:center;gap:28px;padding:20px 30px;border-radius:26px;border:2.5px solid {cy};
background:{'rgba({PN},.72)' if dk else 'rgba(255,255,255,.82)'};box-shadow:0 0 30px rgba({N},.75),inset 0 0 26px rgba({N},.35)}}
.pp .mn{{font-family:Unbounded;font-weight:900;font-style:italic;font-size:46px;line-height:1;color:{fg};white-space:nowrap}}
.pp .mn small{{display:block;font-size:20px;font-style:normal;font-weight:700;color:{cy};margin-top:8px;letter-spacing:2px}}
.pp .sep{{width:3px;align-self:stretch;background:{cy};opacity:.6;border-radius:2px}}
.pp .tx{{font-weight:800;font-size:26px;line-height:1.2;color:{fg};text-transform:uppercase}}
.pp .tx em{{font-style:normal;color:{cy}}}
img.car.pr{{border:2.5px solid {cy}!important;box-shadow:0 0 34px rgba({N},.8)!important}}
.pchip{{display:inline-block;padding:6px 18px;border-radius:40px;background:{neon};color:#fff;font-family:Unbounded;font-weight:800;font-size:24px;box-shadow:0 0 22px rgba({N},.9);margin-bottom:12px}}
</style>"""

def promo_cover(m, col, t, kind):
    pr = m['promo']; dk = t['name'] == 'тёмный'
    beams = ''.join(f'<div class="pb" style="left:{x}px;top:{y}px;width:{w}px;transform:rotate({r}deg)"></div>'
                    for x, y, w, r in ((-120, 300, 700, -24), (560, 250, 700, 26), (-80, 760, 620, 14), (600, 820, 600, -16)))
    if kind == 'A':
        head = f'<div class="ph1 top"><div class="k">{e(pr["big"])}</div><div class="u">{e(pr["sub"])}</div></div>'
        ptop, box = 560, (64, 700, 1022, 955)
        pnl = f'<div class="pp" style="top:{ptop}px"><div class="mn">{v4_title(m)}<small>{e(m["label"])}</small></div><div class="sep"></div><div class="tx">{pr["panel"]}</div></div>'
    else:
        head = (f'<div class="ph1 top"><div class="pchip">{e(pr["chip"])}</div><div class="k">{pr["big_b"]}</div></div>')
        ptop, box = 520, (64, 660, 1022, 955)
        pnl = f'<div class="pp" style="top:{ptop}px"><div class="mn">{v4_title(m)}<small>{e(m["label"])}</small></div><div class="sep"></div><div class="tx">{pr["panel_b"]}</div></div>'
    tiles = ''.join(f'<div class="tile panel"><b>{e(a)}</b><span>{e(b)}</span></div>' for a, b in m['tiles'][:2])
    mid = f'<div class="zone" style="top:985px"><div class="tiles">{tiles}</div></div>'
    ph = col.get('photo', pr.get('photo_default', True))
    if ph:
        c = car(col['img'], box, t, ph, col.get('pos', 'center')).replace('class="car"', 'class="car pr"', 1)
    else:  # 02.11 (TENET 11.11): вырезанное авто на неоновом подиуме, как в референсе дилера
        x0, y0, x1, y1 = box
        c = (f'<div style="position:absolute;z-index:2;left:{x0+40}px;right:{W-x1+40}px;top:{y1-70}px;height:96px;border-radius:50%;border:4px solid {pr.get("neon", "#3d8bff")};'
             f'background:radial-gradient(ellipse at center,rgba({pr.get("neon_rgb", "61,139,255")},.55),rgba(0,0,0,0) 70%);box-shadow:0 0 40px 8px rgba({pr.get("neon_rgb", "61,139,255")},.8),inset 0 0 30px rgba({pr.get("neon_rgb", "61,139,255")},.7)"></div>'
             + re.sub(r'<div class="floor"[^>]*></div>', '', car(col['img'], (x0, y0 + 4, x1, y1 - 12), t, False)))
    body = promo_css(t, pr).replace('{K}', '210' if kind == 'A' else '104') + beams + '<div class="pf"></div>' + hdr(m, t, True) + head + pnl + c + mid + v4_strip(m, t)
    return page(t, body)

ICONS.setdefault('bolt', '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>')
ICONS.setdefault('wheel', '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 3v6.5M4.2 16.5l5.6-3.2M19.8 16.5l-5.6-3.2"/>')

def rp_cover(m, col, t, kind):
    """05.11 (Акос Челны, референс дилера 11842945593.webp): чёрный язычок с логотипом бренда сверху по центру, цветная панель
    с огромным водяным названием модели, авто, ряд из 5 иконок (ТТХ позиции + УТП дилера); внизу 01A — 2 фото салона, 01B — плашка УТП + CTA.
    Палитра — m['rp'] {p1,p2,p3 (градиент панели), sky (акцент)}; тема светлая/тёмная меняет только фон страницы и язычок."""
    rp = m.get('rp', {}); dk = t['name'] == 'тёмный'
    p1, p2, p3, sky = rp.get('p1', '#0A2A73'), rp.get('p2', '#1546B3'), rp.get('p3', '#2B6BE3'), rp.get('sky', '#7FD0FF')
    pg = '#060a16' if dk else '#eef3fb'; tab = '#05070d' if dk else p1
    wm = e(m.get('short', ''))
    fs = 430 if len(wm) <= 2 else (360 if len(wm) <= 3 else 300)
    cells = rp.get('cells') or []
    cl = ''.join(f'<div>{icon(i, 46)}<b>{a}</b></div>' for i, a in cells[:5])
    st = f"""<style>
.s{{background:{pg}!important}}
.rpp{{position:absolute;left:44px;right:44px;top:70px;height:{'1000' if kind == 'A' else '1010'}px;border-radius:30px;z-index:0;overflow:hidden;
background:radial-gradient(ellipse 60% 40% at 50% 62%,rgba(127,208,255,.38),rgba(0,0,0,0) 70%),linear-gradient(165deg,{p1} 0%,{p2} 55%,{p3} 100%)}}
.rpw{{position:absolute;left:0;right:0;top:120px;text-align:center;font-family:Unbounded;font-weight:900;font-size:{fs}px;line-height:1;letter-spacing:-8px;
background:linear-gradient(180deg,rgba(255,255,255,.42) 0%,rgba(127,208,255,.10) 85%);-webkit-background-clip:text;color:transparent;z-index:1}}
.rpt{{position:absolute;left:437px;width:212px;top:0;height:92px;border-radius:0 0 26px 26px;background:{tab};z-index:6;display:flex;align-items:center;justify-content:center}}
.rpt img{{height:19px;max-width:176px}}
.rpd{{position:absolute;left:84px;top:150px;z-index:5;padding:10px 20px;border-radius:12px;background:rgba(255,255,255,.94);color:{p1};font-family:Unbounded;font-weight:800;font-size:22px}}
.rpn{{position:absolute;left:84px;top:216px;z-index:5;color:#fff;font-weight:800;font-size:22px;letter-spacing:3px;text-transform:uppercase;opacity:.92}}
.rpi{{position:absolute;left:64px;right:64px;top:{'900' if kind == 'A' else '880'}px;height:150px;display:flex;z-index:5}}
.rpi div{{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-start;gap:12px;text-align:center;border-right:2px solid rgba(255,255,255,.28);padding:0 8px}}
.rpi div:last-child{{border-right:none}}
.rpi svg{{color:{sky}}}
.rpi b{{color:#fff;font-weight:700;font-size:22px;line-height:1.2}}
.rpph{{position:absolute;top:1100px;bottom:28px;width:487px;border-radius:24px;background-size:cover;background-position:center;z-index:3}}
.rpu{{position:absolute;left:44px;right:44px;top:1104px;height:150px;border-radius:24px;z-index:5;display:flex;align-items:center;gap:26px;padding:0 40px;
background:{'#0f1730' if dk else '#ffffff'};border:3px solid {sky};color:{'#ffffff' if dk else p1};font-family:Unbounded;font-weight:800;font-size:40px;text-transform:uppercase}}
.rpu svg{{color:{sky if dk else p2};flex:none}}
.rpc{{position:absolute;left:44px;right:44px;bottom:28px;height:136px;border-radius:24px;z-index:5;display:flex;align-items:center;justify-content:center;gap:20px;
background:linear-gradient(90deg,{p2},{p3});color:#fff;font-weight:800;font-size:32px}}
</style>"""
    box = (70, 330, 1016, 875) if kind == 'A' else (60, 310, 1026, 860)
    body = st + f'<div class="rpp"><div class="rpw">{wm}</div></div>'
    body += f'<div class="rpt"><img src="{A}/{m["brand_logo"]}_white.svg"></div>'
    if m.get('dealer') and not m.get('no_dealer'):
        body += (f'<img class="rpd" src="{A}/{m["dealer_logo"]}_dark.png" style="height:64px;padding:8px 14px">' if m.get('dealer_logo') else f'<div class="rpd">{e(m["dealer"])}</div>')
    body += f'<div class="rpn">{e(m["label"])}</div>'
    body += car(col['img'], box, t, col.get('photo'), col.get('pos', 'center'))
    body += f'<div class="rpi">{cl}</div>'
    if kind == 'A':
        ph = rp.get('photos') or []
        if len(ph) >= 2:
            body += f'<div class="rpph" style="left:44px;background-image:url({A}/{ph[0]})"></div><div class="rpph" style="right:44px;background-image:url({A}/{ph[1]})"></div>'
        elif ph:  # одно фото салона на всю ширину (другие фото офсайта бывают другого цвета кузова — не путать покупателя)
            body += f'<div class="rpph" style="left:44px;right:44px;width:auto;background-image:url({A}/{ph[0]});background-position:{m.get("salon_pos", "center")}"></div>'
    else:
        u = rp.get('utp_b') or ['gift', 'Резина в подарок']
        body += f'<div class="rpu">{icon(u[0], 64)}<span>{e(u[1])}</span></div>'
        body += f'<div class="rpc">{icon("chat", 44)}<span>{e(m.get("cta_cover") or "Консультация в чате с продавцом")}</span></div>'
    return page(t, body)

def page(t, body):  # 11.11 (Тест/РОЛЬФ revise v2): theme.over_*.extra_css — CSS заказа поверх базового, без ключа — как было
    h = f'<!doctype html><html><head><meta charset="utf-8"><style>{css(t)}{t.get("extra_css", "")}</style></head><body><div class="s">{body}</div></body></html>'
    if t.get('ff'):  # 02.11 (Тест/РОЛЬФ): шрифт дилера/бренда из вложения — theme.over_*.ff = {"text": имя, "head": имя, "faces": [[имя, файл, вес]]}
        ff = t['ff']; fu = (ROOT / 'fonts').as_uri()
        fc = ''.join(f"@font-face{{font-family:'{n}';font-weight:{w};src:url({fu}/{f}) format('opentype')}}" for n, f, w in ff['faces'])
        h = h.replace('<style>', '<style>' + fc, 1).replace('font-family:Manrope', f"font-family:'{ff['text']}'").replace('font-family:Unbounded', f"font-family:'{ff['head']}'")
    return h

def gift(m):
    if not m.get('gift') and m.get('badge'):  # 28.10 (GAC v2): бейдж-УТП позиции (например, японская коробка Aisin — только подтверждённое)
        return f'<div class="badge">{icon(m["badge"][0],40)}<span>{e(m["badge"][1])}</span></div>'
    return f'<div class="badge">{icon("gift",40)}<span>{GIFT}</span></div>' if m.get('gift') else ''

def slides(m, col, t):
    out = {}; tiles = ''.join(f'<div class="tile panel"><b>{e(a)}</b><span>{e(b)}</span></div>' for a, b in m['tiles'])
    g = gift(m); gp = 'margin-top:14px' if g else ''
    # нижняя треть начинается с 985 (запас 20 px под тень авто)
    out['01A_обложка'] = page(t, f'''<div class="glow" style="top:420px"></div>{hdr(m,t)}
<div class="top"><div class="lab">{e(m['label'])}</div><h1 style="font-size:64px">{e(m['title'])}</h1></div>
{car(col['img'], (56, 340, 1030, 950) if col.get('photo') else (40, 380, 1046, 950), t, col.get('photo'), col.get('pos','center'))}
<div class="zone" style="top:985px"><div class="tiles">{tiles}</div><div style="{gp}">{g}</div></div>{bar(m)}''')
    out['01B_обложка'] = page(t, f'''<div class="glow" style="top:380px"></div>{hdr(m,t)}
<div class="top"><div class="lab">{e(m['label'])}</div><h1 style="font-size:64px">{e(m['title'])}</h1></div>
{car(col['img'], (56, 340, 1030, 950) if col.get('photo') else (20, 360, 1066, 950), t, col.get('photo'), col.get('pos','center'))}
<div class="zone" style="top:985px"><div class="big panel"><div class="n">{e(m['big'][0])}<small>{e(m['big'][1])}</small></div><h1>{e(m['big'][2])}</h1></div><div style="{gp}">{g}</div></div>{bar(m)}''')
    if m.get('layout') == 'v4':  # 29.10: обложки по бенчмаркам Ozon (правила, раздел «Бенчмарки Ozon 29.10»)
        out['01A_обложка'] = v4_cover(m, col, t, 'A'); out['01B_обложка'] = v4_cover(m, col, t, 'B')
    if m.get('layout') == 'promo':  # 02.11 (Гедон O&J, промо 11.11 по референсам дилера): неоновые обложки, крупный заголовок акции, светящаяся панель модели
        out['01A_обложка'] = promo_cover(m, col, t, 'A'); out['01B_обложка'] = promo_cover(m, col, t, 'B')
    if m.get('layout') == 'rp':  # 05.11 (Акос Челны): обложки по референсу дилера — водяное название, цветная панель, ряд иконок, фото салона
        out['01A_обложка'] = rp_cover(m, col, t, 'A'); out['01B_обложка'] = rp_cover(m, col, t, 'B')
    out['02_почему'] = page(t, f'''{hdr(m,t)}
<div class="top"><div class="lab">Почему {e(m['short'])}</div><h1>{m['why_h']}</h1></div>
<div class="grid">{''.join(f'<div class="ph panel"><div class="im" style="background-image:url({A}/{p})"></div><div class="cap"><b>{e(a)}</b><span>{e(b)}</span></div></div>' for p, a, b in m['why'])}</div>{bar(m)}''')
    out['03_характеристики'] = page(t, f'''<div class="glow" style="top:330px"></div>{hdr(m,t)}
<div class="top"><div class="lab">Характеристики</div><h1>{m['spec_h']}</h1></div>
{car(col.get('img3', col['img']), (56, 340, 1030, 950) if col.get('photo') else (90, 390, 996, 950), t, col.get('photo'), col.get('pos3', col.get('pos','center')))}
<div class="zone" style="top:985px"><div class="tbl panel">{''.join(f'<div><span>{e(a)}</span><b>{e(b)}</b></div>' for a, b in m['specs'])}</div></div>{bar(m)}''')
    out['04_салон'] = page(t, f'''{hdr(m,t)}
<div class="top"><div class="lab">Салон и комфорт</div><h1>{m['salon_h']}</h1></div>
<div class="photo panel" style="top:350px;height:600px;background-image:url({A}/{m['salon_img']});background-position:{m.get('salon_pos','center')}"></div>
<div class="zone" style="top:985px"><ul class="bl2 panel">{''.join(f'<li>{e(x)}</li>' for x in m['salon'])}</ul></div>{bar(m)}''')
    c5 = [('percent', 'Автокредит', 'Поможем подобрать программу кредитования'), ('swap', 'Трейд-ин', 'Примем ваш автомобиль в зачёт нового'),
          ('star', 'Программы производителя', 'Актуальные условия расскажем в чате'), ('gift' if m.get('gift') else 'key',
          'Подарок' if m.get('gift') else 'Комплектация и цвет', GIFT if m.get('gift') else 'Подберём автомобиль из наличия')]
    c5 = [tuple(x) for x in m['cards5']] if m.get('cards5') else c5  # 11.11 (Автопрестиж revise v2): свои карточки 05/06
    out['05_условия'] = page(t, f'''{hdr(m,t)}
<div class="top"><div class="lab">{e(m.get('lab5') or 'Условия покупки')}</div><h1>{m.get('h5') or 'Удобная покупка<br>нового ' + e(m['short_in'])}</h1></div>
<div class="cards">{''.join(f'<div class="card panel"><div class="i">{icon(i,44)}</div><b>{e(a)}</b><span>{e(b)}</span></div>' for i, a, b in c5)}</div>{bar(m)}''')
    c6 = [('box', 'Автомобили под заказ', m.get('txt_supply') or f"Новые {m['short']} {m['years']} года — сроки поставки в чате") if m.get('in_stock') is False else ('box', 'Автомобили в наличии', f"Новые {m['short']} {m['years']} года"), ('shield', 'Гарантия производителя', m['warranty_short']),
          ('chat', 'Ответим в чате', 'Подберём комплектацию и цвет под ваши задачи'), ('truck', 'Доставка', m.get('txt_delivery') or 'Условия доставки в ваш регион — в чате')]
    c6 = [tuple(x) for x in m['cards6']] if m.get('cards6') else c6
    out['06_дилер'] = page(t, f'''{hdr(m,t)}
<div class="top"><div class="lab">{e(m.get('lab6') or 'Почему ' + m['dealer'])}</div><h1>{m.get('h6') or 'Покупка нового<br>автомобиля у дилера'}</h1></div>
<div class="cards">{''.join(f'<div class="card panel"><div class="i">{icon(i,44)}</div><b>{e(a)}</b><span>{e(b)}</span></div>' for i, a, b in c6)}</div>{bar(m)}''')
    st = ['Выберите комплектацию и цвет', 'Напишите нам в чат на маркетплейсе', 'Менеджер подтвердит наличие и условия', 'Оформим документы', m.get('step5') or 'Получите автомобиль']
    out['07_как_купить'] = page(t, f'''{hdr(m,t)}
<div class="top"><div class="lab">Как купить</div><h1>5 шагов до вашего<br>{e(m['short_dat'])}</h1></div>
<div class="steps">{''.join(f'<div class="step panel"><i>{n}</i>{e(s)}</div>' for n, s in enumerate(st, 1))}</div>{bar(m)}''')
    out['08_чат'] = page(t, f'''<div class="glow" style="top:380px"></div>{hdr(m,t)}
<div class="top"><div class="lab">{e(m['title'])} · {e(m['label'].split(' · ')[-1])}</div><h1 style="font-size:72px;margin-top:14px">Напишите нам в чат</h1></div>
{car(col.get('img8', col['img']), (56, 360, 1030, 950) if col.get('photo8', col.get('photo')) else (60, 400, 1026, 950), t, col.get('photo8', col.get('photo')), col.get('pos8', col.get('pos','center')))}
<div class="zone" style="top:1000px"><p class="txt">{e(m.get('txt8') or 'Подберём комплектацию и цвет, расскажем об условиях покупки и наличии')}</p>
<div class="cta" style="margin-top:28px">{icon('chat',34)}<span>{e(m.get('cta8') or 'Кнопка «Задать вопрос» — в карточке')}</span></div></div>''')
    return out

CHECK_JS = """() => {
 const r = e => e.getBoundingClientRect(); const cars = [...document.querySelectorAll('img.car')].map(r);
 const bad = []; const txt = [...document.querySelectorAll('.top,.zone,.bar,.hdr,.tile,.badge,.tbl,.big,.cta,.strip,.ctab,.pp')];
 for (const c of cars) { if (c.bottom > 965.5) bad.push('car_below_2/3:' + Math.round(c.bottom));
   for (const t of txt) { const b = r(t); if (b.width && b.left < c.right && b.right > c.left && b.top < c.bottom && b.bottom > c.top) bad.push('overlap:' + t.className); } }
 const lim = document.querySelector('.strip') ? r(document.querySelector('.strip')).top - 6 : 1448 - 132 - 6;
 for (const t of document.querySelectorAll('.zone,.cards,.steps,.grid')) if (r(t).bottom > lim && !t.querySelector('.cta')) bad.push('zone_hits_bar:' + t.className + ':' + Math.round(r(t).bottom));
 return bad; }"""

def render(models, outdir, variants=('светлый', 'тёмный')):
    rep = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={'width': W, 'height': H})
        for v in variants:
            for m in models:
                t = theme(m['theme'], v)
                scene = m.get('scene_bg')
                if isinstance(scene, dict):
                    scene = scene.get(v) or scene.get(v.lower())
                if scene:
                    rel = re.search(r'Генератор слайдов/(.+)$', str(scene))  # 13.11: абсолютные пути чужой сессии → путь от генератора
                    scene_path = ROOT / rel.group(1) if rel else Path(scene).expanduser()
                    if not scene_path.is_absolute():
                        scene_path = ROOT / scene_path
                    try:
                        ok = scene_path.exists()
                    except OSError:
                        ok = False
                    if ok:
                        t['scene_bg'] = scene_path.resolve().as_uri()
                    else:
                        rep.append([v, m.get('key'), '-', 'scene_bg', [f'not_found:{scene_path}']])
                for col in m['colors']:
                    d = Path(outdir) / v.capitalize() / m['folder'] / col['folder']; d.mkdir(parents=True, exist_ok=True)
                    tc = t
                    cs = col.get('scene_bg')  # 11.11 (ААА revise v2): фон на уровне цвета {тема: путь}, без затемнения
                    if isinstance(cs, dict) and (cs.get(v) or cs.get(v.lower())):
                        cp = Path(cs.get(v) or cs.get(v.lower())).expanduser(); cp = cp if cp.is_absolute() else ROOT / cp
                        tc = dict(t, scene_bg=cp.resolve().as_uri(), scene_overlay=False)
                    for name, h in slides(m, col, tc).items():
                        if os.environ.get('SLIDES_ONLY') and not name.startswith(tuple(os.environ['SLIDES_ONLY'].split(','))): continue  # 05.11: рендер только части слайдов (напр. SLIDES_ONLY=01)
                        f = ROOT / f'_tmp_{os.getpid()}.html'; f.write_text(h)  # 28.10: свой файл на процесс — параллельный рендер без смешения слайдов
                        pg.goto(f.as_uri()); pg.wait_for_load_state('networkidle'); pg.evaluate('document.fonts.ready')
                        bad = pg.evaluate(CHECK_JS)
                        if bad: rep.append([v, m['key'], col['folder'], name, bad])
                        pg.screenshot(path=str(d / f'{name}.jpg'), type='jpeg', quality=86)
        b.close()
    return rep

if __name__ == '__main__':
    ms = json.load(open(sys.argv[2]))
    vs = sys.argv[3].split(',') if len(sys.argv) > 3 else ('светлый', 'тёмный')
    rep = render(ms, sys.argv[1], vs)
    json.dump(rep, open(Path(sys.argv[1]) / '_check.json', 'w'), ensure_ascii=False, indent=0)
    print('issues', len(rep), json.dumps(rep[:5], ensure_ascii=False))
