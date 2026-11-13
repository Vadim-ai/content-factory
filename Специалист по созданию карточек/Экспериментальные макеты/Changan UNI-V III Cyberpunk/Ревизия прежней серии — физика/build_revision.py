from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from zipfile import ZipFile, ZIP_DEFLATED
import math

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
SRC=ROOT/'00 Заказы/Агат-Changan__26.10.2026/02 Слайды/Светлый/UNI-V III/Спорт 2026/Глубокий чёрный'
ASSETS=ROOT/'Специалист по созданию карточек/Генератор слайдов/assets'
W,H=1086,1448
CYAN=(35,218,255,255); PINK=(255,37,145,255); WHITE=(247,249,255,255); MUTED=(177,194,216,255)
FONT='/System/Library/Fonts/Avenir Next.ttc'
def ft(s,face=2): return ImageFont.truetype(FONT,s,index=face)
def text(d,xy,s,size,color=WHITE,face=2,stroke=0): d.text(xy,s,font=ft(size,face),fill=color,stroke_width=stroke,stroke_fill=(3,6,19,255))
def fit(d,xy,s,maxw,size,color=WHITE,face=2):
 f=ft(size,face)
 while d.textbbox((0,0),s,font=f)[2]>maxw and size>17: size-=1; f=ft(size,face)
 d.text(xy,s,font=f,fill=color,stroke_width=1,stroke_fill=(2,5,18,210))
def track(d,x,y,s,size,color,spacing=2):
 f=ft(size,5)
 for ch in s: d.text((x,y),ch,font=f,fill=color); x+=d.textlength(ch,font=f)+spacing

def bg(n, use_city=True):
 source=Image.open(OUT/'neon_city_background.png').convert('RGB')
 im=ImageOps.fit(source,(W,H),method=Image.Resampling.LANCZOS).convert('RGBA')
 # Dark upper gradient preserves the old neon-noir cover style and keeps the headline readable.
 shade=Image.new('RGBA',(W,H),(0,0,0,0)); px=shade.load()
 for y in range(H):
  a=int(210*max(0,1-y/780))
  if y>1240: a=max(a,int(150*(y-1240)/208))
  if a:
   for x in range(W): px[x,y]=(2,5,19,a)
 im.alpha_composite(shade)
 d=ImageDraw.Draw(im,'RGBA')
 d.line((50,41,1036,41),fill=(CYAN[0],CYAN[1],CYAN[2],85),width=2)
 text(d,(54,51),'АГАТ-АВТО',26,PINK,0,1); track(d,57,94,'CHANGAN UNI-V III  /  SPORT  /  2026',17,MUTED,2)
 # concise matching corner marks and previous-series progress markers
 d.line((50,145,50,183),fill=CYAN,width=4); d.line((50,145,90,145),fill=CYAN,width=4)
 for i in range(7): d.rounded_rectangle((55+i*26,1395,72+i*26,1401),radius=3,fill=PINK if i==n-1 else (145,164,187,140))
 d.text((986,1372),f'{n:02d}/07',font=ft(17,5),fill=MUTED)
 return im

def crop(file,box): return Image.open(SRC/file).convert('RGB').crop(box)

def frame(im,photo,box,accent=CYAN,mode='contain'):
 x1,y1,x2,y2=box; w=x2-x1; h=y2-y1
 glow=Image.new('RGBA',(W,H),(0,0,0,0)); gd=ImageDraw.Draw(glow)
 gd.rounded_rectangle((x1,y1,x2,y2),radius=23,outline=(accent[0],accent[1],accent[2],130),width=7)
 im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(15)))
 d=ImageDraw.Draw(im,'RGBA'); d.rounded_rectangle(box,radius=20,fill=(8,13,28,255),outline=accent,width=3)
 pad=8; iw=w-pad*2; ih=h-pad*2
 if mode=='cover': p=ImageOps.fit(photo,(iw,ih),method=Image.Resampling.LANCZOS)
 else:
  p=photo.copy(); p.thumbnail((iw,ih),Image.Resampling.LANCZOS)
  # neutral studio surround is retained from the source photograph
  back=Image.new('RGB',(iw,ih),(232,231,226)); back.paste(p,((iw-p.width)//2,(ih-p.height)//2)); p=back
 im.alpha_composite(p.convert('RGBA'),(x1+pad,y1+pad))

def car_layer(im,top,width=1030):
 car=Image.open(ASSETS/'agat_uni_v_iii_15.png').convert('RGBA')
 ratio=width/car.width; car=car.resize((width,int(car.height*ratio)),Image.Resampling.LANCZOS)
 x=(W-width)//2; y=top
 # Soft contact shadow on the road, outside the unmodified car cutout.
 shadow=Image.new('RGBA',(W,H),(0,0,0,0)); sd=ImageDraw.Draw(shadow)
 sd.ellipse((x+90,y+car.height-35,x+width-65,y+car.height+42),fill=(0,0,0,155))
 im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(22)))
 im.alpha_composite(car,(x,y))
 # restrained cyan/pink light haze around the car, not painted onto its body
 aura=Image.new('RGBA',(W,H),(0,0,0,0)); ad=ImageDraw.Draw(aura)
 ad.ellipse((x+10,y+car.height-40,x+width-10,y+car.height+70),outline=(40,210,255,55),width=16)
 im.alpha_composite(aura.filter(ImageFilter.GaussianBlur(23)))

def footer_cta(d,label='НАПИШИТЕ НАМ В ЧАТ'):
 d.rounded_rectangle((55,1308,1031,1360),radius=13,fill=(5,12,28,225),outline=(CYAN[0],CYAN[1],CYAN[2],155),width=2)
 text(d,(80,1320),label,20,WHITE,2)

names=['01_Ты_актёр_первого_плана.jpg','02_235_hp_6_3_сек.jpg','03_Активный_спойлер.jpg','04_Электронная_заслонка.jpg','05_256_цветов.jpg','06_Подогрев.jpg','07_Сравнение_ТО.jpg']

# Real source crops, without generated bodywork or changed vehicle geometry.
moving_front=Image.open(ASSETS/'agat_uni_v_iii_f0.jpg').convert('RGB')
rear=Image.open(ASSETS/'agat_uni_v_iii_f1.jpg').convert('RGB')
seats=Image.open(ASSETS/'agat_uni_v_iii_f2.jpg').convert('RGB')
cockpit=Image.open(ASSETS/'agat_uni_v_iii_f3.jpg').convert('RGB')
console=Image.open(ASSETS/'agat_uni_v_iii_g6.jpg').convert('RGB')

# 01 — previous emotional cover and neon city composition; only the car asset is replaced.
im=bg(1); d=ImageDraw.Draw(im,'RGBA')
text(d,(53,197),'ТЫ АКТЁР',86,WHITE,0,1); fit(d,(53,288),'ПЕРВОГО ПЛАНА',970,75,WHITE,0)
d.line((58,390,393,390),fill=PINK,width=5); text(d,(58,411),'2.0T  ·  235 hp  ·  8AT',25,WHITE,2)
car_layer(im,570,1030); d=ImageDraw.Draw(im,'RGBA'); footer_cta(d)
im.convert('RGB').save(OUT/names[0],quality=96,optimize=True)

# 02 — same NFS styling, exact performance values; unchanged photo cutout.
im=bg(2); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'РАЗГОН — ТВОЯ РЕПЛИКА',20,CYAN,2)
text(d,(55,205),'235',111,WHITE,0); text(d,(312,253),'hp',42,CYAN,2)
d.rounded_rectangle((56,350,487,506),radius=18,fill=(3,10,26,218),outline=PINK,width=3)
text(d,(80,363),'0—100',53,WHITE,0); text(d,(82,429),'КМ/Ч',21,MUTED,5)
d.rounded_rectangle((518,350,1029,506),radius=18,fill=(3,10,26,218),outline=CYAN,width=3)
text(d,(544,363),'6,3',68,WHITE,0); text(d,(729,401),'СЕК',26,CYAN,2)
frame(im,moving_front,(55,600,1031,1112),CYAN,'cover'); d=ImageDraw.Draw(im,'RGBA'); text(d,(61,1163),'2.0T  ·  390 Н·м  ·  8AT  ·  FWD',25,WHITE,2); footer_cta(d)
im.convert('RGB').save(OUT/names[1],quality=96,optimize=True)

# 03 — unique supplied rear photograph supports active spoiler; no AI-made rear body.
im=bg(3); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'АКТИВНАЯ АЭРОДИНАМИКА',20,CYAN,2)
text(d,(55,204),'СПОЙЛЕР',72,WHITE,0); text(d,(55,286),'НЕ ДЛЯ ДЕКОРА',58,PINK,0)
frame(im,rear,(55,405,1031,945),PINK,'cover'); d=ImageDraw.Draw(im,'RGBA')
text(d,(61,1091),'Поднимается на скорости.',28,WHITE,2); text(d,(61,1136),'Спортивный акцент UNI-V III.',24,MUTED,5); footer_cta(d)
im.convert('RGB').save(OUT/names[2],quality=96,optimize=True)

# 04 — exhaust feature uses infographic only, without reusing a rear view.
im=bg(4); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'ЗВУКОВОЙ ХАРАКТЕР',20,PINK,2)
text(d,(55,205),'ЗВУЧИТ',77,WHITE,0); text(d,(55,294),'ПО-ТВОЕМУ',70,CYAN,0)
text(d,(61,422),'ЭЛЕКТРОННАЯ ЗАСЛОНКА',31,WHITE,0); text(d,(61,468),'ВЫХЛОПНОЙ СИСТЕМЫ',29,WHITE,0)
d.rounded_rectangle((70,570,1016,1030),radius=26,fill=(3,9,24,230),outline=CYAN,width=3)
for cx,col in ((325,PINK),(760,CYAN)):
 d.ellipse((cx-135,675,cx+135,945),outline=col,width=12)
 d.ellipse((cx-75,735,cx+75,885),outline=(255,255,255,185),width=5)
 for j in range(5): d.line((cx-55,795+j*9,cx+55,795+j*9),fill=(255,255,255,115),width=2)
for i,x in enumerate(range(61,720,21)):
 h=12+int(31*abs(math.sin(i*.77))); d.rounded_rectangle((x,1160-h,x+8,1160+h),radius=4,fill=PINK if i%4==0 else CYAN)
footer_cta(d); im.convert('RGB').save(OUT/names[3],quality=96,optimize=True)

# 05 — unique cockpit photograph from the supplied model media library.
im=bg(5); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'САЛОН В ТВОЁМ ЦВЕТЕ',20,CYAN,2); text(d,(55,207),'256',126,WHITE,0); text(d,(331,250),'ЦВЕТОВ',43,PINK,2)
frame(im,cockpit,(55,390,1031,855),PINK,'cover'); d=ImageDraw.Draw(im,'RGBA')
text(d,(61,868),'АТМОСФЕРНАЯ ПОДСВЕТКА',31,WHITE,0)
for i,c in enumerate([(40,211,255,255),(61,120,255,255),(148,71,255,255),(255,43,145,255),(255,129,66,255)]):
 x=62+i*180; d.rounded_rectangle((x,938,x+130,956),radius=8,fill=c)
text(d,(61,1000),'Выбери оттенок под своё настроение.',23,MUTED,5); footer_cta(d)
im.convert('RGB').save(OUT/names[4],quality=96,optimize=True)

# 06 — unique seats photograph from the supplied model media library.
im=bg(6); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'КОМФОРТ В ЛЮБУЮ ПОГОДУ',19,CYAN,2)
text(d,(55,204),'ТЕПЛО',75,WHITE,0); text(d,(55,290),'ТАМ, ГДЕ НУЖНО',55,PINK,0)
frame(im,seats,(55,405,1031,790),CYAN,'cover'); d=ImageDraw.Draw(im,'RGBA')
items=[('СИДЕНЬЯ','передние и задние'),('РУЛЬ','подогрев'),('СТЁКЛА','лобовое и заднее')]
for i,(a,b) in enumerate(items):
 y=830+i*112; d.rounded_rectangle((58,y,1028,y+91),radius=15,fill=(3,10,26,224),outline=(CYAN if i%2==0 else PINK),width=2)
 text(d,(82,y+17),a,25,WHITE,0); text(d,(440,y+24),b,20,MUTED,5)
footer_cta(d); im.convert('RGB').save(OUT/names[5],quality=96,optimize=True)

# 07 — unique interior detail photograph with the previous mirror-comparison concept. No invented service prices.
im=bg(7); d=ImageDraw.Draw(im,'RGBA'); track(d,58,160,'СТОИМОСТЬ ВЛАДЕНИЯ',20,CYAN,2)
text(d,(55,203),'СРАВНИВАЕМ',61,WHITE,0); text(d,(55,278),'НЕ ТОЛЬКО ЭМОЦИИ',46,PINK,0)
# mirror motif is a simple graphic, not an altered car/interior image
d.rounded_rectangle((245,383,841,550),radius=48,fill=(3,9,24,238),outline=CYAN,width=3)
for x,c in [(420,CYAN),(666,PINK)]:
 d.ellipse((x-38,429,x+2,469),outline=c,width=4); d.ellipse((x+13,429,x+53,469),outline=c,width=4)
 d.line((x-54,484,x+68,484),fill=(c[0],c[1],c[2],150),width=3)
text(d,(304,509),'BMW 3',17,MUTED,5); text(d,(578,509),'MERCEDES C',17,MUTED,5)
frame(im,console,(55,610,1031,1110),CYAN,'cover'); d=ImageDraw.Draw(im,'RGBA')
text(d,(61,1163),'СВЕРИМ РЕГЛАМЕНТ И РАСХОДЫ ДО ПОКУПКИ',22,WHITE,2); footer_cta(d)
im.convert('RGB').save(OUT/names[6],quality=96,optimize=True)

# Review contact sheet.
files=[OUT/n for n in names]; sheet=Image.new('RGB',(4*270,2*370),(225,227,232)); sd=ImageDraw.Draw(sheet)
for i,p in enumerate(files):
 im=Image.open(p); im.thumbnail((250,333)); x=(i%4)*270+10; y=(i//4)*370+24; sheet.paste(im,(x,y)); sd.text((x,y-17),p.name[:26],fill=(20,25,35))
sheet.save(OUT/'Превью_прежний_стиль_реальная_машина.jpg',quality=93)
pdf=OUT/'CHANGAN_UNI-V_7_карточек_прежний_стиль.pdf'; c=canvas.Canvas(str(pdf),pagesize=(540,720),pageCompression=1); c.setTitle('CHANGAN UNI-V III — киберпанк серия, правка физики')
for p in files: c.drawImage(ImageReader(str(p)),0,0,width=540,height=720); c.showPage()
c.save()
with ZipFile(OUT/'CHANGAN_UNI-V_JPG_прежний_стиль.zip','w',ZIP_DEFLATED) as z:
 for p in files: z.write(p,arcname=p.name)
print('Created',len(files),'revised cards in',OUT)
