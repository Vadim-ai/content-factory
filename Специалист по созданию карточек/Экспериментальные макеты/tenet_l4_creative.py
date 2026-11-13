"""Three visual directions for the TENET PLUS L4 Elegance test card.

Uses only the exact-color hero photo and facts already present in the test order.
Run from the workspace root; outputs are isolated in that order's 08 Видео folder.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
ORDER = ROOT / "00 Заказы/Тест__02.11.2026"
ASSETS = ROOT / "Специалист по созданию карточек/Генератор слайдов/assets"
FONTS = ROOT / "Специалист по созданию карточек/Генератор слайдов/fonts"
OLD_COVER = ORDER / "02 Слайды/Светлый/L4/Элегант 1.5T DCT FWD (147 л.с.) 2026/Белый снег/01B_обложка.jpg"
HERO = ASSETS / "tenetplus_l4_белый_снег.jpg"
OUT = ORDER / "08 Видео/Экспериментальные карточки"
W, H = 1086, 1448
REGULAR = str(FONTS / "tenetsans_Regular.otf")
BOLD = str(FONTS / "tenetsans_Bold.otf")
HEAD = str(FONTS / "tenetsans_SemiExpandedBold.otf")


def font(size, kind="regular"):
    return ImageFont.truetype({"regular": REGULAR, "bold": BOLD, "head": HEAD}[kind], size)


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def fit_photo(canvas, source, box, radius=26, bg="#171b20", border=None):
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    rounded(ImageDraw.Draw(canvas), box, radius, bg, outline=border, width=2 if border else 1)
    # Fill the composition frame by trimming only scene margins, keeping the car intact.
    photo = ImageOps.fit(source, (width - 8, height - 8), Image.Resampling.LANCZOS, centering=(0.5, 0.53))
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layer.paste(photo, ((width - photo.width) // 2, (height - photo.height) // 2))
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
    canvas.paste(layer.convert("RGB"), (x0, y0), mask)


def logo_crops():
    cover = Image.open(OLD_COVER).convert("RGB")
    # Cropped from the approved test cover so the real logos and dealer mark are preserved.
    brand = cover.crop((42, 44, 270, 128))
    dealer = cover.crop((734, 35, 1042, 132))
    return brand, dealer


def header(canvas, dark=False):
    d = ImageDraw.Draw(canvas)
    fill = (245, 243, 238) if dark else (255, 255, 255)
    rounded(d, (38, 32, W - 38, 138), 24, fill)
    brand, dealer = logo_crops()
    brand.thumbnail((238, 76), Image.Resampling.LANCZOS)
    dealer.thumbnail((276, 86), Image.Resampling.LANCZOS)
    canvas.paste(brand, (56, 46))
    canvas.paste(dealer, (W - 56 - dealer.width, 42))


def centered(draw, text, y, fnt, fill, x0=0, x1=W):
    box = draw.textbbox((0, 0), text, font=fnt)
    x = x0 + ((x1 - x0) - (box[2] - box[0])) // 2
    draw.text((x, y), text, font=fnt, fill=fill)


def chip(draw, box, title, value, fill, ink, accent=None):
    rounded(draw, box, 22, fill, outline=accent)
    x0, y0, x1, y1 = box
    draw.text((x0 + 20, y0 + 13), title, font=font(21, "bold"), fill=ink)
    draw.text((x0 + 20, y0 + 43), value, font=font(27, "head"), fill=ink)


def save(image, filename):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / filename
    image.save(path, quality=94, optimize=True)
    return path


def cinematic(photo):
    bg = Image.new("RGB", (W, H), "#10151b")
    d = ImageDraw.Draw(bg)
    header(bg, dark=True)
    d.text((58, 177), "L4  /  ЭЛЕГАНТ  /  2026", font=font(25, "bold"), fill="#a8bac9")
    d.text((46, 218), "147", font=font(178, "head"), fill="#f5f5f1")
    d.text((390, 311), "л.с.", font=font(46, "bold"), fill="#4ab8ff")
    d.text((62, 383), "1.5T  ·  225 Н·м  ·  6DCT", font=font(32, "bold"), fill="#d8e3eb")
    d.line((60, 431, W - 60, 431), fill="#34414d", width=2)
    fit_photo(bg, photo, (38, 452, W - 38, 1012), radius=28, bg="#202a34", border="#45a9e8")
    d.text((60, 1042), "МОЩНОСТЬ И ТЯГА", font=font(22, "bold"), fill="#6abef0")
    chip(d, (48, 1080, 365, 1190), "КЛИРЕНС", "166 мм", "#202933", "#f4f6f7", "#34414d")
    chip(d, (385, 1080, 702, 1190), "БАГАЖНИК", "458 / до 1284 л", "#202933", "#f4f6f7", "#34414d")
    chip(d, (722, 1080, 1039, 1190), "ПРИВОД", "передний", "#202933", "#f4f6f7", "#34414d")
    rounded(d, (48, 1230, 1039, 1379), 26, "#47aef0")
    d.text((78, 1250), "ЭЛЕГАНТ · 5 МЕСТ", font=font(26, "head"), fill="#07131c")
    d.text((78, 1300), "Камера кругового обзора 540°", font=font(31, "bold"), fill="#07131c")
    return save(bg, "01_Кинематографичная.jpg")


def technical(photo):
    bg = Image.new("RGB", (W, H), "#f0f2ef")
    d = ImageDraw.Draw(bg)
    header(bg)
    d.text((58, 174), "L4  ·  ЭЛЕГАНТ", font=font(26, "bold"), fill="#50677b")
    d.text((56, 219), "ТЕХНИКА", font=font(79, "head"), fill="#172633")
    d.text((59, 303), "БЕНЗИН 1.5T  /  РОБОТ 6DCT", font=font(25, "bold"), fill="#33485a")
    fit_photo(bg, photo, (42, 360, W - 42, 905), radius=24, bg="#dedfd9", border="#d0d5d2")
    # Strong asymmetric data rail; all figures are read from the confirmed L4 Elegance passport.
    rounded(d, (42, 932, W - 42, 1130), 26, "#182d3b")
    d.text((68, 953), "МОЩНОСТЬ", font=font(21, "bold"), fill="#9cb2c0")
    d.text((68, 984), "147", font=font(90, "head"), fill="#ffffff")
    d.text((275, 1035), "л.с.", font=font(31, "bold"), fill="#8dcfff")
    d.line((417, 965, 417, 1097), fill="#506675", width=2)
    d.text((458, 953), "КРУТЯЩИЙ МОМЕНТ", font=font(21, "bold"), fill="#9cb2c0")
    d.text((458, 1001), "225 Н·м", font=font(60, "head"), fill="#ffffff")
    d.text((58, 1160), "ГАБАРИТЫ", font=font(21, "bold"), fill="#617789")
    d.text((58, 1194), "4505 × 1820 × 1635 мм", font=font(39, "head"), fill="#172633")
    chip(d, (42, 1270, 350, 1390), "КЛИРЕНС", "166 мм", "#ffffff", "#172633", "#d0d5d2")
    chip(d, (388, 1270, 696, 1390), "БАГАЖНИК", "458 / до 1284 л", "#ffffff", "#172633", "#d0d5d2")
    chip(d, (734, 1270, 1042, 1390), "КОРОБКА", "6 ступеней", "#ffffff", "#172633", "#d0d5d2")
    return save(bg, "02_Техно-паспорт.jpg")


def feature_first(photo):
    bg = Image.new("RGB", (W, H), "#f2ede3")
    d = ImageDraw.Draw(bg)
    header(bg)
    d.text((58, 174), "L4  ·  ЭЛЕГАНТ", font=font(24, "bold"), fill="#8b5739")
    d.text((44, 205), "540°", font=font(148, "head"), fill="#d65b36")
    d.text((62, 360), "КАМЕРА КРУГОВОГО", font=font(33, "head"), fill="#1d2a33")
    d.text((62, 406), "ОБЗОРА", font=font(33, "head"), fill="#1d2a33")
    # Slim vertical marker gives the hero photo a different, magazine-like composition.
    d.rounded_rectangle((997, 197, 1024, 443), radius=13, fill="#d65b36")
    fit_photo(bg, photo, (42, 480, W - 42, 1055), radius=28, bg="#e2d8ca", border="#e2d8ca")
    d.text((58, 1080), "КОМФОРТ И ТЕХНОЛОГИИ", font=font(22, "bold"), fill="#8b5739")
    rounded(d, (42, 1120, 534, 1301), 25, "#ffffff", outline="#e3d7c6", width=2)
    d.text((66, 1140), "01  ПОДОГРЕВ", font=font(24, "head"), fill="#1d2a33")
    d.text((66, 1182), "Сиденья водителя и", font=font(23, "regular"), fill="#4b565e")
    d.text((66, 1212), "переднего пассажира", font=font(23, "regular"), fill="#4b565e")
    rounded(d, (552, 1120, 1044, 1301), 25, "#ffffff", outline="#e3d7c6", width=2)
    d.text((576, 1140), "02  АКУСТИКА", font=font(24, "head"), fill="#1d2a33")
    d.text((576, 1182), "Аудиосистема", font=font(23, "regular"), fill="#4b565e")
    d.text((576, 1212), "с 6 динамиками", font=font(23, "regular"), fill="#4b565e")
    rounded(d, (42, 1324, 1044, 1410), 22, "#1d2a33")
    d.text((68, 1340), "1.5T  ·  147 л.с.  ·  225 Н·м  ·  ПЕРЕДНИЙ ПРИВОД", font=font(25, "head"), fill="#ffffff")
    return save(bg, "03_УТП-впереди.jpg")



def marketplace_mix(photo):
    """Image-first marketplace cover with aligned title, full car, and a calm fact rail."""
    bg = Image.new("RGB", (W, H), "#17232d")
    header(bg, dark=True)
    d = ImageDraw.Draw(bg)
    # A dedicated title row keeps all copy clear of the photograph and each other.
    d.text((58, 168), "TENET PLUS", font=font(23, "bold"), fill="#b9c7d1")
    d.text((54, 200), "L4", font=font(88, "head"), fill="#ffffff")
    rounded(d, (253, 218, 429, 272), 15, "#df493b")
    centered(d, "ЭЛЕГАНТ", 232, font(23, "bold"), "#ffffff", 253, 429)
    d.text((465, 232), "1.5T  ·  6DCT  ·  ПЕРЕДНИЙ ПРИВОД", font=font(21, "bold"), fill="#ffffff")
    # Contain the official photo so neither end of the car is cropped.
    photo_box = (42, 294, W - 42, 1004)
    x0, y0, x1, y1 = photo_box
    fitted = ImageOps.contain(photo, (x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    px, py = x0 + (x1 - x0 - fitted.width) // 2, y0 + (y1 - y0 - fitted.height) // 2
    bg.paste(fitted, (px, py))
    # White feature tag sits in the sky area and does not cover the vehicle.
    rounded(d, (64, 330, 343, 426), 20, "#f4f1e9")
    d.text((82, 341), "540°", font=font(43, "head"), fill="#d84b3c")
    d.text((230, 352), "КАМЕРА", font=font(17, "bold"), fill="#172633")
    d.text((230, 379), "КРУГОВОГО ОБЗОРА", font=font(12, "bold"), fill="#172633")
    # Consistent three-column fact rail with equal widths and shared baselines.
    rail_top, rail_bottom = 1030, 1292
    d.rectangle((0, rail_top, W, rail_bottom), fill="#f4f1e9")
    facts = [("147 л.с.", "МОЩНОСТЬ", "225 Н·м"), ("166 мм", "КЛИРЕНС", "передний привод"), ("458 л", "БАГАЖНИК", "до 1284 л")]
    col_w = (W - 116) // 3
    for i, (value, label, detail) in enumerate(facts):
        left = 58 + i * col_w
        if i:
            d.line((left - 18, 1070, left - 18, 1252), fill="#c7c7c2", width=2)
        d.text((left, 1072), value, font=font(34, "head"), fill="#172633")
        d.text((left, 1125), label, font=font(17, "bold"), fill="#65727b")
        d.text((left, 1175), detail, font=font(18, "regular"), fill="#34434d")
    rounded(d, (40, 1320, W - 40, 1405), 24, "#e44d3f")
    centered(d, "КОНСУЛЬТАЦИЯ В ЧАТЕ С ПРОДАВЦОМ", 1343, font(25, "bold"), "#ffffff", 40, W - 40)
    return save(bg, "04_Микс-маркетплейс.jpg")


def magazine_mix(photo):
    """Mix image-first scenic cover with an editorial split and a punchy exact fact."""
    bg = Image.new("RGB", (W, H), "#f3f0e9")
    # Dark title field, photographic centerpiece, and light fact rail.
    d = ImageDraw.Draw(bg)
    d.rectangle((0, 0, W, 385), fill="#17232d")
    header(bg, dark=True)
    d = ImageDraw.Draw(bg)
    d.text((55, 166), "ГОРОДСКОЙ РИТМ.", font=font(24, "bold"), fill="#b4c1ca")
    d.text((47, 206), "L4", font=font(113, "head"), fill="#ffffff")
    d.text((274, 235), "ЭЛЕГАНТ", font=font(39, "head"), fill="#67b8e8")
    d.text((58, 327), "1.5T  ·  147 л.с.  ·  6DCT", font=font(24, "bold"), fill="#ffffff")
    bg.paste(ImageOps.fit(photo, (W, 693), Image.Resampling.LANCZOS, centering=(0.5, 0.53)), (0, 385))
    # Editorial side label, relying on confirmed trim data.
    rounded(d, (46, 431, 300, 555), 18, "#ffffff")
    d.text((67, 446), "225", font=font(54, "head"), fill="#d84b3c")
    d.text((237, 468), "Н·м", font=font(24, "bold"), fill="#172633")
    d.text((67, 516), "КРУТЯЩИЙ МОМЕНТ", font=font(16, "bold"), fill="#51616c")
    d.text((58, 1107), "ПРОСТРАНСТВО ДЛЯ ВАЖНОГО", font=font(25, "head"), fill="#172633")
    d.text((60, 1153), "458 л", font=font(51, "head"), fill="#d84b3c")
    d.text((237, 1170), "объём багажника", font=font(24, "regular"), fill="#34434d")
    d.line((58, 1225, W - 58, 1225), fill="#c9c7c0", width=2)
    # Bottom facts arranged as a clean editorial strip, not separate promo cards.
    facts = [("166 мм", "клиренс"), ("540°", "камера обзора"), ("6", "динамиков")]
    starts = [58, 395, 741]
    for x, (v, lab) in zip(starts, facts):
        d.text((x, 1248), v, font=font(30, "head"), fill="#172633")
        d.text((x, 1291), lab, font=font(19, "regular"), fill="#596872")
    rounded(d, (42, 1350, W - 42, 1410), 18, "#17232d")
    centered(d, "TENET PLUS L4  ·  ЭЛЕГАНТ  ·  2026", 1367, font(21, "bold"), "#ffffff", 42, W - 42)
    return save(bg, "05_Редакционный-микс.jpg")


def main():
    photo = Image.open(HERO).convert("RGB")
    outputs = [cinematic(photo), technical(photo), feature_first(photo), marketplace_mix(photo), magazine_mix(photo)]
    # Contact sheet for quick review; each original cover remains available at full resolution.
    thumb_w, thumb_h, gap = 360, 480, 22
    board = Image.new("RGB", (thumb_w * 3 + gap * 4, thumb_h * 2 + gap * 3 + 56), "#e9e9e6")
    draw = ImageDraw.Draw(board)
    labels = ["01 · Кинематографичная", "02 · Техно-паспорт", "03 · УТП впереди", "04 · Микс маркетплейсов", "05 · Редакционный микс"]
    for i, path in enumerate(outputs):
        x = gap + (i % 3) * (thumb_w + gap)
        y = gap + (i // 3) * (thumb_h + 34 + gap)
        im = Image.open(path).convert("RGB")
        im = ImageOps.fit(im, (thumb_w, thumb_h), Image.Resampling.LANCZOS)
        board.paste(im, (x, y))
        draw.text((x + 3, y + thumb_h + 7), labels[i], font=font(22, "bold"), fill="#172633")
    board.save(OUT / "Сравнение.jpg", quality=90, optimize=True)
    for p in outputs:
        print(p)
    print(OUT / "Сравнение.jpg")


if __name__ == "__main__":
    main()
