"""Титульный лист «Пакета на согласование» (решение CPO 26.10.2026): первая страница — название дилера крупно.

Использование в скрипте пакета (узел 9):
    sys.path.insert(0, str(<корень конвейера> / 'Интеграции')); from pkg_cover import cover
    h = [f'<style>{CSS}</style>', cover(O)]   # O — папка заказа; дальше содержимое пакета со второй страницы
Данные берутся из «00 От дилера/заявка_kaiten.json» (dealer, brand, marketplaces, kaiten_id, id);
любое поле можно переопределить: cover(O, dealer='…', brand='…', mp='Ozon и WB', note='v2: …').
Логотип дилера — только файлом из «00 От дилера» (тёмная версия для белого листа); нет файла — только название.
"""
import json, html, re, datetime
from pathlib import Path
e = html.escape
CSS = """.cv{height:240mm;display:flex;flex-direction:column;page-break-after:always}
.cv-k{font-size:8.5pt;letter-spacing:2px;color:#777}
.cv-mid{margin-top:58mm}
.cv-for{font-size:11pt;letter-spacing:1px;color:#666;text-transform:uppercase}
.cv-logo{max-height:30mm;max-width:95mm;display:block;margin:8mm 0 4mm}
.cv-dealer{font-size:42pt;font-weight:800;line-height:1.05;margin:4mm 0 8mm;color:#15171c}
.cv-t{font-size:19pt;font-weight:700;color:#15171c}
.cv-sub{font-size:12.5pt;color:#333;margin-top:2mm}
.cv-note{font-size:10pt;color:#555;margin-top:5mm}
.cv-meta{margin-top:auto;font-size:9pt;color:#666;border-top:1px solid #ddd;padding-top:3mm}"""
MP = {'ozon': 'Ozon', 'wb': 'WB', 'wildberries': 'WB'}
LIGHT = re.compile(r'черн|чёрн|black|светл|main|основн|dark-on|для светлого', re.I)
DARKBG = re.compile(r'бел|white|тёмн|темн|для т', re.I)

def find_logo(order_dir):
    d = next(Path(order_dir).glob('00*От дилера'), None)
    if not d: return None
    fs = [f for f in d.iterdir() if f.suffix.lower() in ('.png', '.svg', '.jpg', '.jpeg', '.webp') and re.search(r'лого|logo', f.name, re.I)]
    fs.sort(key=lambda f: (bool(DARKBG.search(f.name)) and not LIGHT.search(f.name), not re.search(r'main|основн', f.name, re.I), not LIGHT.search(f.name), f.name))
    return fs[0] if fs else None

def order_info(order_dir):
    p = next(Path(order_dir).glob('00*От дилера/заявка_kaiten.json'), None)
    return json.load(open(p)).get('order', {}) if p else {}

def cover(order_dir, dealer=None, brand=None, mp=None, note=None, date=None, logo='auto'):
    o = order_info(order_dir)
    dealer = dealer or o.get('dealer') or Path(order_dir).name.split('_')[0]
    brand = brand if brand is not None else (o.get('brand') or '')
    if mp is None:
        mp = ' и '.join(dict.fromkeys(MP.get(m.lower(), m) for m in o.get('marketplaces', []))) or ''
    date = date or datetime.date.today().strftime('%d.%m.%Y')
    lg = find_logo(order_dir) if logo == 'auto' else (Path(logo) if logo else None)
    sub = ' · '.join(x for x in (brand, mp) if x)
    meta = ' · '.join(x for x in (f'Заказ {o["id"]}' if o.get('id') else '', f'Kaiten #{o["kaiten_id"]}' if o.get('kaiten_id') else '', f'подготовлено {date}') if x)
    return (f'<style>{CSS}</style><div class="cv"><div class="cv-k">E.CAR · КОНВЕЙЕР КАРТОЧЕК</div><div class="cv-mid">'
            f'<div class="cv-for">Подготовлено для</div>'
            + (f'<img class="cv-logo" src="{lg.resolve().as_uri()}">' if lg else '')
            + f'<div class="cv-dealer">{e(dealer)}</div><div class="cv-t">Пакет на согласование</div>'
            + (f'<div class="cv-sub">{e(sub)}</div>' if sub else '')
            + (f'<div class="cv-note">{e(note)}</div>' if note else '')
            + f'</div><div class="cv-meta">{e(meta)}</div></div>')


# CPO 13.11: пакет на согласование — выборка из нескольких моделей (экономия рендера и токенов).
def sample_note(shown, total, models=None, theme_hint=True):
    """Аннотация для титула пакета и комментария Kaiten, когда в пакете не все позиции.
    shown — позиций в пакете, total — позиций в заказе (строк Excel дилера), models — названия показанных моделей."""
    m = f" ({', '.join(models)})" if models else ""
    t = " Выберите тему (светлая или тёмная) — сделаем весь заказ в ней." if theme_hint else ""
    return (f"Для согласования показаны {shown} из {total} позиций{m}: дизайн, структура слайдов, тексты. "
            f"После «Согласовано» сделаем все позиции и цвета построчно по вашему Excel.{t}")
