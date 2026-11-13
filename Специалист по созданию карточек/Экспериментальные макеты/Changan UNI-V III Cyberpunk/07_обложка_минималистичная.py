from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 1086, 1448
im = Image.open(HERE / '07_чёрный_nfs_реалистичная_перспектива.png').convert('RGBA').resize((W, H), Image.Resampling.LANCZOS)
d = ImageDraw.Draw(im, 'RGBA')
font = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
regular = '/System/Library/Fonts/Supplemental/Arial.ttf'

# Small model label, one emotional headline, one verified technical fact.
d.rounded_rectangle((56, 66, 454, 119), radius=13, fill=(3, 9, 22, 135), outline=(44, 208, 255, 190), width=2)
d.text((76, 77), 'CHANGAN  UNI-V III', font=ImageFont.truetype(font, 25), fill=(242, 247, 255, 255))
d.text((56, 157), 'ТЫ ОБ ЭТОМ', font=ImageFont.truetype(font, 82), fill=(248, 250, 255, 255), stroke_width=1, stroke_fill=(2, 8, 21, 200))
d.text((56, 250), 'МЕЧТАЛ В ДЕТСТВЕ', font=ImageFont.truetype(font, 68), fill=(248, 250, 255, 255), stroke_width=1, stroke_fill=(2, 8, 21, 200))
d.rounded_rectangle((58, 375, 298, 447), radius=17, fill=(5, 13, 30, 175), outline=(237, 46, 137, 210), width=2)
d.text((79, 390), '235 л.с.', font=ImageFont.truetype(font, 35), fill=(248, 250, 255, 255))
im.convert('RGB').save(HERE / '07_чёрный_nfs_минимализм.jpg', quality=96, optimize=True)
