from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
import math

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
DEALER_LOGO = ROOT / '00 Заказы/Агат-Changan__26.10.2026/00 От дилера/логотип Агат-Авто (файл).png'
W, H = 1086, 1448
CYAN = (45, 216, 255, 255)
PINK = (255, 43, 139, 255)
WHITE = (247, 249, 255, 255)
MUTED = (190, 206, 223, 255)
FONT_FAMILY = '/System/Library/Fonts/Avenir Next.ttc'

def f(size, bold=True, impact=False):
    face = 0 if impact else (2 if bold else 5)  # Bold / Demi Bold / Medium, all with Cyrillic
    return ImageFont.truetype(FONT_FAMILY, size, index=face)

def tracked(d, xy, value, size, color, spacing=1.2, face=5):
    font = ImageFont.truetype(FONT_FAMILY, size, index=face)
    x, y = xy
    for character in value:
        d.text((x, y), character, font=font, fill=color)
        x += d.textlength(character, font=font) + spacing

def base(filename, topdark=True):
    im = ImageOps.fit(Image.open(HERE / filename).convert('RGB'), (W, H), method=Image.Resampling.LANCZOS).convert('RGBA')
    shade = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    px = shade.load()
    for y in range(H):
        if topdark and y < 610:
            a = int(205 * max(0, 1 - y / 760))
        elif y > 1030:
            a = int(190 * min(1, (y - 1030) / 250))
        else:
            a = 0
        if a:
            for x in range(W): px[x, y] = (2, 7, 20, a)
    im.alpha_composite(shade)
    return im

def text(d, xy, s, size, color=WHITE, bold=True, impact=False, stroke=0, stroke_fill=(1,5,15,230)):
    d.text(xy, s, font=f(size,bold,impact), fill=color, stroke_width=stroke, stroke_fill=stroke_fill)

def fit_text(d, xy, s, maxw, size, color=WHITE, bold=True, impact=False):
    font=f(size,bold,impact)
    while d.textbbox((0,0),s,font=font)[2] > maxw and size > 16:
        size-=1; font=f(size,bold,impact)
    d.text(xy,s,font=font,fill=color,stroke_width=1,stroke_fill=(1,5,15,220))

def pill(d, box, label, edge=CYAN, size=26):
    d.rounded_rectangle(box, radius=18, fill=(4,12,27,205), outline=edge, width=3)
    x1,y1,x2,y2=box
    ft=f(size)
    bb=d.textbbox((0,0),label,font=ft)
    d.text((x1+22,y1+(y2-y1-(bb[3]-bb[1]))//2-3),label,font=ft,fill=WHITE)

def add_brand(im):
    src=Image.open(DEALER_LOGO).convert('RGBA')
    box=src.getchannel('A').getbbox()
    src=src.crop(box)
    p=src.load()
    for y in range(src.height):
        for x in range(src.width):
            r,g,b,a=p[x,y]
            if a==0: continue
            if r>g*1.35 and r>b*1.1: p[x,y]=(255,42,129,a)
            else: p[x,y]=(247,249,255,a)
    src.thumbnail((350,100),Image.Resampling.LANCZOS)
    # Neon paint aura plus an angled wordmark gives the dealer mark a street-racing tag feel.
    glow=Image.new('RGBA',src.size,(255,44,131,0)); glow.putalpha(src.getchannel('A').filter(ImageFilter.GaussianBlur(10)))
    layer=Image.new('RGBA',(430,145),(0,0,0,0))
    layer.alpha_composite(glow,(37,23)); layer.alpha_composite(src,(37,23))
    layer=layer.rotate(2.5,Image.Resampling.BICUBIC,expand=True)
    im.alpha_composite(layer,(28,34))
    d=ImageDraw.Draw(im,'RGBA')
    d.line([(50,155),(254,143),(320,152)],fill=PINK,width=7)
    for x,y,r in [(68,149,5),(284,150,4),(305,158,3),(42,152,3)]: d.ellipse((x-r,y-r,x+r,y+r),fill=PINK)

def footer(d,n):
    # Tiny progress ticks instead of a solid footer band.
    y=1394
    for i in range(7):
        x=58+i*24
        d.rounded_rectangle((x,y,x+15,y+5),radius=3,fill=PINK if i==n-1 else (160,180,205,100))
    d.text((1000,1370),f'{n:02d}/07',font=f(18),fill=(230,238,250,225))

NAMES={1:'01_обложка_актёр-первого-плана.jpg',2:'02_235-hp_разгон-до-100.jpg',3:'03_активный-спойлер.jpg',4:'04_электронная-заслонка-выхлопа.jpg',5:'05_подсветка-256-цветов.jpg',6:'06_подогрев-сидений-руля-стёкол.jpg',7:'07_сравнение-стоимости-ТО.jpg'}

def save(im,n):
    out=HERE/NAMES[n]
    im.convert('RGB').save(out,quality=96,optimize=True)

# 01 — Cover: approved dark glossy Changan, emotional hook, dealer identity as neon tag.
im=base('07_чёрный_nfs_реалистичная_перспектива.png')
add_brand(im); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,196),'CHANGAN UNI-V III  /  SPORT  /  2026',19,(185,211,233,245),spacing=1)
text(d,(52,252),'ТЫ АКТЁР',91)
fit_text(d,(52,355),'ПЕРВОГО ПЛАНА',W-110,76)
d.line((58,462,382,462),fill=CYAN,width=4)
d.text((58,478),'2.0T  ·  235 hp  ·  8AT',font=f(25),fill=WHITE)
footer(d,1); save(im,1)

# 02 — Factory acceleration and power, with two readable performance gauges.
im=base('series_front_detail.png'); d=ImageDraw.Draw(im,'RGBA')
d.text((58,75),'ДИНАМИКА UNI-V III',font=f(23,False),fill=CYAN)
d.rounded_rectangle((55,830,520,1058),radius=24,fill=(3,9,23,220),outline=PINK,width=3)
d.text((82,842),'235',font=f(106,True,True),fill=WHITE)
d.text((330,892),'hp',font=f(42),fill=CYAN)
d.text((83,977),'МОЩНОСТЬ',font=f(20,False),fill=MUTED)
d.rounded_rectangle((550,830,1030,1058),radius=24,fill=(3,9,23,220),outline=CYAN,width=3)
d.text((582,842),'6,3',font=f(106,True,True),fill=WHITE)
d.text((823,892),'с',font=f(42),fill=PINK)
d.text((585,977),'0-100 КМ/Ч',font=f(20,False),fill=MUTED)
d.line((82,1091,1000,1091),fill=(180,205,226,150),width=2)
d.text((82,1117),'2.0T  ·  390 Н·м  ·  8AT',font=f(28,False),fill=WHITE)
# Connected speed scale completes the infographic without adding dense copy.
d.line((83,1200,998,1200),fill=(46,210,251,175),width=5)
d.ellipse((73,1190,93,1210),fill=CYAN); d.ellipse((988,1190,1008,1210),fill=PINK)
d.text((82,1220),'0',font=f(20),fill=MUTED); d.text((914,1220),'100 КМ/Ч',font=f(20),fill=MUTED)
footer(d,2); save(im,2)

# 03 — Active spoiler and downforce.
im=base('series_rear.png'); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,75),'АКТИВНАЯ АЭРОДИНАМИКА',22,CYAN,spacing=1.2)
fit_text(d,(56,128),'СПОЙЛЕР ВЫХОДИТ НА СЦЕНУ',W-110,66)
d.text((60,220),'Поднимается на скорости',font=f(28,False),fill=WHITE)
d.text((60,260),'и увеличивает прижимную силу',font=f(24,False),fill=MUTED)
# Neon pointer toward the raised spoiler, without covering the car.
d.line([(785,465),(902,535),(920,666)],fill=CYAN,width=4)
d.ellipse((774,454,796,476),outline=CYAN,width=4)
d.ellipse((914,660,926,672),fill=CYAN)
footer(d,3); save(im,3)

# 04 — Electronic exhaust flap, twin-exhaust visual and restrained sound-wave infographic.
im=base('series_rear_detail.png'); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,75),'ЗВУКОВОЙ ХАРАКТЕР',22,PINK,spacing=1.4)
text(d,(56,132),'ЗВУЧИТ',84)
text(d,(56,222),'ПО-ТВОЕМУ',78)
d.text((60,330),'Электронная заслонка',font=f(28,False),fill=WHITE)
d.text((60,370),'выхлопной системы',font=f(28,False),fill=WHITE)
# Graphic waveform, pure vector annotation rather than a fake product feature.
xs=range(60,520,18); mid=1160
for i,x in enumerate(xs):
    h=14+int(37*abs(math.sin(i*0.77)))
    d.rounded_rectangle((x,mid-h,x+8,mid+h),radius=4,fill=CYAN if i%3 else PINK)
footer(d,4); save(im,4)

# 05 — 256-color ambient lighting.
im=base('series_interior_neon.png'); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,73),'САЛОН В ТВОЁМ ЦВЕТЕ',22,CYAN,spacing=1.2)
text(d,(55,130),'256',145)
d.text((370,211),'ЦВЕТОВ',font=f(48),fill=WHITE)
d.text((62,318),'Атмосферная подсветка',font=f(28),fill=WHITE)
# Compact color spectrum arc to make the numeric USP instantly legible.
colors=[(38,214,255,255),(57,128,255,255),(146,72,255,255),(255,45,143,255),(255,111,76,255)]
for i,c in enumerate(colors):
    d.rounded_rectangle((62+i*72,382,118+i*72,393),radius=5,fill=c)
footer(d,5); save(im,5)

# 06 — Heated comfort, exact equipment from the approved vehicle description.
im=base('series_seats.png'); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,72),'КОМФОРТ В ЛЮБОЙ СЕЗОН',22,CYAN,spacing=1.2)
text(d,(54,130),'СОГРЕВАЕТ',70)
d.text((60,232),'Подогрев:',font=f(31),fill=WHITE)
items=[('СИДЕНИЙ','передних и задних рядов'),('РУЛЯ',''),('СТЁКОЛ','лобового и заднего')]
for i,(head,sub) in enumerate(items):
    y=302+i*124
    d.rounded_rectangle((60,y,1025,y+94),radius=18,fill=(3,10,25,190),outline=PINK if i==0 else CYAN,width=2)
    d.ellipse((83,y+23,131,y+71),outline=PINK if i==0 else CYAN,width=3)
    d.arc((96,y+32,118,y+61),190,350,fill=WHITE,width=4)
    d.line((102,y+29,102,y+20),fill=WHITE,width=3); d.line((112,y+29,112,y+20),fill=WHITE,width=3)
    d.text((155,y+14),head,font=f(26),fill=WHITE)
    if sub: d.text((155,y+50),sub,font=f(20,False),fill=MUTED)
footer(d,6); save(im,6)

# 07 — Maintenance transparency with requested BMW 3 Series and Mercedes C-Class headlights in the mirror.
im=base('series_mirror.png'); d=ImageDraw.Draw(im,'RGBA')
tracked(d,(58,72),'СТОИМОСТЬ ВЛАДЕНИЯ',22,CYAN,spacing=1.2)
text(d,(54,125),'BMW 3',68)
d.text((316,150),'·',font=f(52),fill=PINK)
text(d,(375,125),'MERCEDES C',57)
d.text((60,220),'УЖЕ В ЗЕРКАЛЕ',font=f(43),fill=WHITE)
d.rounded_rectangle((58,1050,1025,1248),radius=23,fill=(2,8,21,218),outline=CYAN,width=3)
d.text((89,1080),'ЦЕНУ ТО УЗНАЕШЬ ДО ПОКУПКИ',font=f(30),fill=WHITE)
d.text((89,1132),'Сравним регламент и расходы заранее.',font=f(25,False),fill=MUTED)
d.line((89,1195,440,1195),fill=PINK,width=5)
footer(d,7); save(im,7)

print('Готово: 7 карточек')
