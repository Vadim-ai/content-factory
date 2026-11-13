from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE=Path(__file__).resolve().parent
ROOT=Path(__file__).resolve().parents[3]
ORDER=ROOT/'00 Заказы/Агат-Changan__26.10.2026'
SLIDE=ORDER/'02 Слайды/Светлый/UNI-V III/Спорт 2026/Ослепительный красный/01B_обложка.jpg'
CAR_PATH=ROOT/'Специалист по созданию карточек/Генератор слайдов/assets/agat_uni_v_iii_22.png'
DEALER=ORDER/'00 От дилера/логотип Агат-Авто (файл).png'
BG=HERE/'cyber_neon_city.png'
W,H=1086,1448
BLACK='/System/Library/Fonts/Supplemental/Arial Black.ttf'
BOLD='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
REG='/System/Library/Fonts/Supplemental/Arial.ttf'

def F(size,kind='black'):
 return ImageFont.truetype({'black':BLACK,'bold':BOLD,'regular':REG}[kind],size)
def twidth(d,s,f):
 b=d.textbbox((0,0),s,font=f);return b[2]-b[0]
def centered(d,s,y,f,fill,x0=0,x1=W):
 d.text((x0+(x1-x0-twidth(d,s,f))//2,y),s,font=f,fill=fill)
def pill(d,box,fill,outline=None,width=1,r=20):d.rounded_rectangle(box,radius=r,fill=fill,outline=outline,width=width)

canvas=Image.open(BG).convert('RGBA').resize((W,H),Image.Resampling.LANCZOS)
d=ImageDraw.Draw(canvas)
# Replace generated placeholder boxes with an opaque unified footer area.
fade=Image.new('RGBA',(W,390),(4,7,15,0)); px=fade.load()
for y in range(390):
 a=min(255,int(255*max(0,(y-20)/75)))
 for x in range(W):px[x,y]=(4,7,15,a)
canvas.alpha_composite(fade,(0,1058)); d=ImageDraw.Draw(canvas)
# Real dealer + brand marks from the approved source artwork/assets.
pill(d,(38,28,W-38,132),'#f2f1ed',r=24)
ref=Image.open(SLIDE).convert('RGB')
brand=ref.crop((53,54,367,111));brand.thumbnail((330,66),Image.Resampling.LANCZOS)
canvas.paste(brand,(55,47))
dealer=Image.open(DEALER).convert('RGBA');dealer.thumbnail((270,55),Image.Resampling.LANCZOS)
canvas.alpha_composite(dealer,(W-60-dealer.width,52))
d=ImageDraw.Draw(canvas)
# Strong, emotional headline: one message, two lines, high contrast.
d.text((58,158),'CHANGAN UNI-V III  ·  СПОРТ  ·  2026',font=F(25,'bold'),fill='#ff3dcc')
d.text((54,200),'ТЫ ОБ ЭТОМ',font=F(84),fill='#ffffff',stroke_width=1,stroke_fill='#101629')
d.text((54,292),'МЕЧТАЛ В ДЕТСТВЕ.',font=F(70),fill='#fff000',stroke_width=1,stroke_fill='#101629')
# One unmistakable technical proof badge.
pill(d,(58,385,474,520),'#e90c46',outline='#ff52a6',width=3,r=24)
d.text((82,393),'235',font=F(76),fill='#ffffff')
d.text((270,431),'Л.С.',font=F(36,'bold'),fill='#ffffff')
d.text((84,481),'2.0T  ·  390 Н·м  ·  8AT',font=F(22,'bold'),fill='#ffffff')
# Exact red model photo; halo is added behind, vehicle pixels remain unchanged.
car=Image.open(CAR_PATH).convert('RGBA');car=car.crop(car.getchannel('A').getbbox())
target_w=1030;car=car.resize((target_w,round(car.height*target_w/car.width)),Image.Resampling.LANCZOS)
a=car.getchannel('A');x=(W-target_w)//2;y=585
halo=Image.new('RGBA',car.size,'#14d8ff');halo.putalpha(a.filter(ImageFilter.GaussianBlur(24)).point(lambda v:int(v*.30)))
shadow=Image.new('RGBA',car.size,'#050710');shadow.putalpha(a.filter(ImageFilter.GaussianBlur(18)).point(lambda v:int(v*.42)))
canvas.alpha_composite(halo,(x,y));canvas.alpha_composite(shadow,(x+4,y+12));canvas.alpha_composite(car,(x,y))
d=ImageDraw.Draw(canvas)
# Only two readable, relevant equipment proofs.
pill(d,(42,1035,532,1193),'#101521',outline='#ff2f86',width=3,r=22)
d.text((67,1055),'АКТИВНЫЙ СПОЙЛЕР',font=F(29,'bold'),fill='#ffffff')
d.text((67,1106),'и электронная заслонка выхлопа',font=F(20,'regular'),fill='#d6e4f3')
pill(d,(554,1035,1044,1193),'#101521',outline='#21d8ff',width=3,r=22)
d.text((579,1055),'256 ЦВЕТОВ',font=F(31,'bold'),fill='#fff000')
d.text((579,1106),'атмосферной подсветки',font=F(22,'regular'),fill='#d6e4f3')
# Purchase terms are visible, plain and separate from the product claim.
pill(d,(42,1220,1044,1410),'#f4f1eb',outline='#f4f1eb',width=1,r=24)
d.text((69,1237),'АВТО ПОД ЗАКАЗ',font=F(34),fill='#171b24')
d.text((69,1281),'Срок поставки, доставка, кредит и трейд-ин —',font=F(21,'regular'),fill='#343b48')
d.text((69,1312),'уточняем до оформления в чате.',font=F(21,'regular'),fill='#343b48')
pill(d,(700,1340,1018,1390),'#e90c46',r=15)
centered(d,'НАПИСАТЬ В ЧАТ',1348,F(20,'bold'),'#ffffff',700,1018)
canvas.convert('RGB').save(HERE/'04_Ты-об-этом-мечтал.jpg',quality=95,optimize=True)
print(HERE/'04_Ты-об-этом-мечтал.jpg')
