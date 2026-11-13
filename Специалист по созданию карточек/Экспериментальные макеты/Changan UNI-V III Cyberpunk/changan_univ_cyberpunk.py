"""Three cyberpunk-oriented experimental covers for CHANGAN UNI-V III Sport.
All car imagery and facts come from the approved Агат-Changan order; only the
background plates are generated abstract scenes. Outputs stay in this folder.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
ORDER = ROOT / '00 Заказы/Агат-Changan__26.10.2026'
SLIDE = ORDER / '02 Слайды/Светлый/UNI-V III/Спорт 2026/Ослепительный красный/01B_обложка.jpg'
CAR = ROOT / 'Специалист по созданию карточек/Генератор слайдов/assets/agat_uni_v_iii_22.png'
DEALER_LOGO = ORDER / '00 От дилера/логотип Агат-Авто (файл).png'
W, H = 1086, 1448
FONT_BOLD = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
FONT_BLACK = '/System/Library/Fonts/Supplemental/Arial Black.ttf'
FONT_REG = '/System/Library/Fonts/Supplemental/Arial.ttf'


def font(size, bold=True):
    return ImageFont.truetype(FONT_BLACK if bold else FONT_REG, size)


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text_width(draw, txt, f):
    b = draw.textbbox((0, 0), txt, font=f)
    return b[2] - b[0]


def fit_lines(draw, text, max_w, size, min_size=38):
    while size >= min_size:
        f = font(size)
        if text_width(draw, text, f) <= max_w:
            return f
        size -= 2
    return font(min_size)


def logo_header(canvas, dark=False):
    d = ImageDraw.Draw(canvas)
    paper = '#f1f0ec'
    rounded(d, (38, 28, W - 38, 132), 24, paper)
    # Real Changan wordmark is cropped from the already approved slide artwork.
    reference = Image.open(SLIDE).convert('RGB')
    brand = reference.crop((53, 54, 367, 111))
    brand.thumbnail((340, 68), Image.Resampling.LANCZOS)
    canvas.paste(brand, (55, 48))
    dealer = Image.open(DEALER_LOGO).convert('RGBA')
    dealer.thumbnail((270, 55), Image.Resampling.LANCZOS)
    canvas.alpha_composite(dealer, (W - 60 - dealer.width, 53))


def add_car(canvas, glow='#00eaff'):
    car = Image.open(CAR).convert('RGBA')
    alpha = car.getchannel('A')
    bbox = alpha.getbbox()
    car = car.crop(bbox)
    target_w = 1030
    car = car.resize((target_w, round(car.height * target_w / car.width)), Image.Resampling.LANCZOS)
    # Restrained neon rim and floor shadow; exact official car pixels remain intact.
    a = car.getchannel('A')
    halo = Image.new('RGBA', car.size, glow)
    halo.putalpha(a.filter(ImageFilter.GaussianBlur(22)).point(lambda x: int(x * .35)))
    shadow = Image.new('RGBA', car.size, '#020711')
    shadow.putalpha(a.filter(ImageFilter.GaussianBlur(18)).point(lambda x: int(x * .48)))
    x = (W - target_w) // 2
    y = 670
    canvas.alpha_composite(halo, (x, y + 2))
    canvas.alpha_composite(shadow, (x + 5, y + 12))
    canvas.alpha_composite(car, (x, y))


def common_top(canvas, kicker, headline, subline, accent, text_color):
    logo_header(canvas)
    d = ImageDraw.Draw(canvas)
    d.text((58, 159), kicker, font=font(24), fill=accent)
    # Two manually wrapped lines prevent the long Russian hooks from drifting.
    lines = headline.split('\n')
    y = 204
    max_w = 960
    for line in lines:
        f = fit_lines(d, line, max_w, 82, 50)
        d.text((52, y), line, font=f, fill=text_color, stroke_width=1 if text_color == '#ffffff' else 0)
        bb = d.textbbox((52, y), line, font=f)
        y = bb[3] + 5
    if subline:
        d.text((60, y + 10), subline, font=font(23, False), fill=text_color)


def fact_panel(d, box, value, label, fill, ink, accent):
    rounded(d, box, 22, fill, outline=accent, width=2)
    x0, y0, x1, y1 = box
    f = fit_lines(d, value, x1 - x0 - 28, 28, 19)
    d.text((x0 + 14, y0 + 14), value, font=f, fill=ink)
    d.text((x0 + 14, y0 + 54), label, font=font(15, False), fill=ink)


def finish(canvas, theme, file_name, facts):
    # Replace the decorative placeholder panels in the generated backdrop with a clean,
    # controlled information zone that does not double the borders.
    top = 1078
    overlay = Image.new('RGBA', (W, H - top), (5, 7, 14, 0))
    pix = overlay.load()
    for y in range(H - top):
        alpha = min(255, int(255 * (y / 80)))
        for x in range(W): pix[x, y] = (5, 7, 14, alpha)
    canvas.alpha_composite(overlay, (0, top))
    d = ImageDraw.Draw(canvas)
    text_col = theme['text']
    d.text((58, 1110), 'ПОЗИЦИЯ: 2.0T  ·  235 Л.С.  ·  390 Н·М  ·  8AT', font=font(22), fill=text_col)
    x0, gap, width, row_top, height = 42, 16, 323, 1160, 116
    for i, (value, label) in enumerate(facts):
        x = x0 + i * (width + gap)
        fill = '#121521'
        rounded(d, (x, row_top, x + width, row_top + height), 19, fill, outline=theme['accent'], width=2)
        vf = fit_lines(d, value, width - 26, 25, 18)
        lf = fit_lines(d, label, width - 26, 16, 12)
        d.text((x + 13, row_top + 13), value, font=vf, fill=text_col)
        d.text((x + 13, row_top + 61), label, font=lf, fill=text_col)
    purchase = 'ПОД ЗАКАЗ  ·  СРОК, ДОСТАВКУ, КРЕДИТ И TRADE-IN УТОЧНИМ ДО ОФОРМЛЕНИЯ В ЧАТЕ'
    pf = fit_lines(d, purchase, 1000, 18, 14)
    width_text = text_width(d, purchase, pf)
    d.text(((W - width_text)//2, 1310), purchase, font=pf, fill=text_col)
    canvas.convert('RGB').save(HERE / file_name, quality=94, optimize=True)


def cover(bg_name, kicker, headline, subline, accent, text_color, glow, light, file_name, facts):
    bg = Image.open(HERE / bg_name).convert('RGBA').resize((W, H), Image.Resampling.LANCZOS)
    common_top(bg, kicker, headline, subline, accent, text_color)
    add_car(bg, glow)
    finish(bg, {'text': text_color, 'accent': accent, 'light': light}, file_name, facts)
    return HERE / file_name


def main():
    outputs = [
        cover('cyber_red_amber.png', 'CHANGAN UNI-V III  ·  СПОРТ  ·  2026',
              '256 ЦВЕТОВ.\nКАКОЙ ТВОЙ?', 'Атмосферная подсветка и 4 режима движения', '#fff000', '#ffffff', '#ff174d', False, '01_256-цветов.jpg', [('256 ЦВЕТОВ', 'атмосферная подсветка'), ('4 РЕЖИМА', 'Эко · Комфорт · Спорт · Трек'), ('ПАНОРАМА', 'крыша для комплектации Спорт')]),
        cover('cyber_graphite_red.png', 'СПОРТ — ЭТО НЕ ТОЛЬКО РЕЖИМ',
              'СПОЙЛЕР\nНЕ ДЛЯ ДЕКОРА.', 'Активный задний спойлер · регулируемая заслонка выхлопа', '#ff263f', '#ffffff', '#ff173d', False, '02_активный-спойлер.jpg', [('АКТИВНЫЙ', 'задний спойлер'), ('ЗАСЛОНКА', 'регулируемая, электронная'), ('235 Л.С.', 'двигатель 2.0T · 8AT')]),
        cover('cyber_neon_city.png', 'CHANGAN UNI-V III  ·  2.0T  ·  8AT',
              'ЛИФТБЕК.\n235 Л.С.\nБЕЗ ПОЛУТОНОВ.', '235 л.с. · 390 Н·м · передний привод', '#ff31cf', '#ffffff', '#26caff', False, '03_235-сил.jpg', [('235 Л.С.', 'турбированный двигатель 2.0T'), ('390 Н·м', 'крутящий момент'), ('8AT', 'автоматическая коробка')]),
    ]
    tw, th, gap = 360, 480, 24
    board = Image.new('RGB', (tw*3+gap*4, th+84+gap*2), '#e9e9e6')
    d = ImageDraw.Draw(board)
    names = ['01 · Свет/настроение', '02 · Активный спойлер', '03 · Силовой крючок']
    for i,p in enumerate(outputs):
        im = ImageOps.fit(Image.open(p).convert('RGB'), (tw,th), Image.Resampling.LANCZOS)
        x=gap+i*(tw+gap); y=gap
        board.paste(im,(x,y)); d.text((x+2,y+th+8),names[i],font=font(20),fill='#172633')
    board.save(HERE/'Сравнение.jpg',quality=91,optimize=True)
    print('\n'.join(map(str,outputs)))
    print(HERE/'Сравнение.jpg')

if __name__=='__main__':
    main()
