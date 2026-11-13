from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from zipfile import ZipFile,ZIP_DEFLATED
import math, random
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
ASSETS=ROOT/'Специалист по созданию карточек/Генератор слайдов/assets'
W,H=1086,1448; FONT='/System/Library/Fonts/Avenir Next.ttc'
BLACK=(14,16,24,255); WHITE=(255,255,255,255)
PALETTES=[((255,97,22),(255,218,20),(36,198,211)),((28,93,220),(155,47,207),(255,226,38)),((37,190,119),(255,212,38),(229,42,91)),((238,39,43),(255,128,18),(255,239,63)),((190,42,172),(50,199,209),(255,215,35)),((45,183,105),(242,223,34),(50,98,219)),((111,52,201),(237,51,99),(255,215,55))]
def font(n,face=0): return ImageFont.truetype(FONT,n,index=face)
def gradient(c1,c2):
 im=Image.new('RGBA',(W,H)); p=im.load()
 for y in range(H):
  t=y/(H-1)
  col=tuple(int(c1[i]*(1-t)+c2[i]*t) for i in range(3))+(255,)
  for x in range(W): p[x,y]=col
 return im
def base(n):
 a,b,c=PALETTES[n-1]; im=gradient(a,b); d=ImageDraw.Draw(im,'RGBA')
 # 90s toy-car trading-card cues: bold color panels, radial streaks, halftone dots, thick ink borders.
 cx,cy=820,470
 for ang in range(0,360,13):
  rad=math.radians(ang); ex=cx+1700*math.cos(rad); ey=cy+1700*math.sin(rad)
  d.line((cx,cy,ex,ey),fill=(255,255,255,28),width=10 if ang%26==0 else 4)
 d.ellipse((-200,900,400,1500),fill=(c[0],c[1],c[2],185))
 # halftone cluster
 for y in range(1020,1330,30):
  for x in range(790,1080,30):
   r=4+int((x-790)/100); d.ellipse((x-r,y-r,x+r,y+r),fill=(255,255,255,110))
 # layered racing stripes
 d.polygon([(0,1140),(1086,970),(1086,1040),(0,1210)],fill=(255,255,255,100))
 d.polygon([(0,1195),(1086,1025),(1086,1075),(0,1245)],fill=(c[0],c[1],c[2],220))
 # thick outer trim
 d.rounded_rectangle((20,20,1066,1428),radius=35,outline=(17,20,28,255),width=15)
 d.rounded_rectangle((31,31,1055,1417),radius=30,outline=(255,255,255,225),width=5)
 # small issue marker, avoiding use of the exact Turbo magazine wordmark
 d.rounded_rectangle((58,51,320,105),radius=16,fill=(255,255,255,245),outline=(16,18,24,255),width=4)
 d.text((74,55),'UNI-V  /  2026',font=font(22),fill=(BLACK))
 # little red/yellow issue tag like collectible blister cards
 d.ellipse((924,53,1020,149),fill=(239,43,47,255),outline=(255,255,255,255),width=5)
 d.text((940,78),f'{n:02d}',font=font(31),fill=WHITE)
 return im

def title(im,lines,sub=None):
 layer=Image.new('RGBA',(W,300),(0,0,0,0)); d=ImageDraw.Draw(layer,'RGBA')
 y=0
 for i,line in enumerate(lines):
  col=WHITE if i%2==0 else (255,244,49,255)
  f=font(70 if len(line)<19 else 57,0)
  while d.textbbox((0,0),line,font=f,stroke_width=4)[2]>970: f=font(f.size-2,0)
  d.text((10,y),line,font=f,fill=col,stroke_width=5,stroke_fill=(15,16,24,255))
  y+=78
 if sub: d.text((16,y+2),sub,font=font(24),fill=(18,20,28,255),stroke_width=1,stroke_fill=(255,255,255,150))
 im.alpha_composite(layer.rotate(-2,Image.Resampling.BICUBIC,expand=False),(47,132))

def frame(im,photo,box,accent=(255,255,255,255),mode='cover'):
 x1,y1,x2,y2=box; w=x2-x1; h=y2-y1
 d=ImageDraw.Draw(im,'RGBA')
 d.rounded_rectangle((x1-8,y1-8,x2+8,y2+8),radius=24,fill=(18,18,23,255),outline=(255,255,255,255),width=6)
 d.rounded_rectangle(box,radius=20,fill=(255,255,255,255),outline=(18,20,26,255),width=5)
 if mode=='cover': p=ImageOps.fit(photo.convert('RGB'),(w-18,h-18),method=Image.Resampling.LANCZOS)
 else:
  p=photo.convert('RGBA'); p.thumbnail((w-18,h-18),Image.Resampling.LANCZOS)
  back=Image.new('RGBA',(w-18,h-18),(248,244,226,255)); back.alpha_composite(p,((w-18-p.width)//2,(h-18-p.height)//2)); p=back.convert('RGB')
 im.alpha_composite(p.convert('RGBA'),(x1+9,y1+9))
 d=ImageDraw.Draw(im,'RGBA'); d.rounded_rectangle(box,radius=20,outline=(18,20,26,255),width=5)

def carcut(): return Image.open(ASSETS/'agat_uni_v_iii_15.png').convert('RGBA')
def photo(name): return Image.open(ASSETS/name).convert('RGB')
def caption(d,txt,y=1150):
 d.rounded_rectangle((55,y,1030,y+108),radius=22,fill=(255,255,255,242),outline=(15,18,24,255),width=5)
 f=font(30,0)
 while d.textbbox((0,0),txt,font=f)[2]>910: f=font(f.size-1,0)
 d.text((78,y+30),txt,font=f,fill=(17,19,26,255),stroke_width=1)
def car_on_card(im,top=600,width=1000):
 car=carcut(); car=car.resize((width,int(car.height*width/car.width)),Image.Resampling.LANCZOS)
 x=(W-width)//2; y=top
 sh=Image.new('RGBA',(W,H),(0,0,0,0)); sd=ImageDraw.Draw(sh); sd.ellipse((x+80,y+car.height-24,x+width-55,y+car.height+45),fill=(0,0,0,130))
 im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18))); im.alpha_composite(car,(x,y))

names=['01_Turbo_главная.jpg','02_Динамика.jpg','03_Спойлер.jpg','04_Звук.jpg','05_Подсветка.jpg','06_Зимний_пакет.jpg','07_Расходы.jpg']
# 01: factory cutout on a loud retro card background, untouched car pixels.
im=base(1); title(im,['ПЕРВЫЙ ПЛАН','ТВОЙ'], 'CHANGAN UNI-V III SPORT · 235 hp'); car_on_card(im,520,1000); d=ImageDraw.Draw(im,'RGBA'); caption(d,'ТЫ ОБ ЭТОМ МЕЧТАЛ В ДЕТСТВЕ',1150); im.convert('RGB').save(OUT/names[0],quality=96)
# 02: distinct real model media photo, front motion angle.
im=base(2); title(im,['235 hp','6,3 СЕКУНДЫ'], 'РАЗГОН 0–100 КМ/Ч · 2.0T · 390 Н·м'); frame(im,photo('agat_uni_v_iii_f0.jpg'),(55,435,1031,1030),(255,255,255,255)); d=ImageDraw.Draw(im,'RGBA'); caption(d,'КОРОТКИЙ ХОД. ГРОМКИЙ ЭФФЕКТ.',1150); im.convert('RGB').save(OUT/names[1],quality=96)
# 03: unique rear photo, active spoiler.
im=base(3); title(im,['СПОЙЛЕР','ВЫХОДИТ НА СЦЕНУ'], 'АКТИВНАЯ АЭРОДИНАМИКА'); frame(im,photo('agat_uni_v_iii_f1.jpg'),(55,435,1031,1030),(255,255,255,255)); d=ImageDraw.Draw(im,'RGBA'); caption(d,'НЕ ДЛЯ ДЕКОРА. ДЛЯ ХАРАКТЕРА.',1150); im.convert('RGB').save(OUT/names[2],quality=96)
# 04: no reused vehicle photo; bold infographic for the exhaust flap.
im=base(4); title(im,['ЗВУЧИТ','ПО-ТВОЕМУ'], 'ЭЛЕКТРОННАЯ ЗАСЛОНКА ВЫХЛОПА'); d=ImageDraw.Draw(im,'RGBA')
d.rounded_rectangle((75,460,1011,1030),radius=30,fill=(20,20,26,255),outline=(255,255,255,255),width=7)
for cx,col in ((345,(255,239,45,255)),(740,(42,215,229,255))):
 d.ellipse((cx-138,570,cx+138,846),outline=col,width=18); d.ellipse((cx-75,633,cx+75,783),outline=(255,255,255,255),width=8)
 for j in range(7): d.line((cx-58,673+j*12,cx+58,673+j*12),fill=(255,255,255,160),width=3)
for i,x in enumerate(range(115,960,24)):
 h=18+int(74*abs(math.sin(i*.8))); d.rounded_rectangle((x,950-h,x+11,950+h),radius=5,fill=(255,239,45,255) if i%3 else (42,215,229,255))
caption(d,'СПОРТИВНЫЙ ТЕМБР — ПО ТВОЕМУ НАСТРОЕНИЮ',1150); im.convert('RGB').save(OUT/names[3],quality=96)
# 05: distinct cockpit photo.
im=base(5); title(im,['256 ЦВЕТОВ','ТВОЯ АТМОСФЕРА'], 'ПОДСВЕТКА ИНТЕРЬЕРА'); frame(im,photo('agat_uni_v_iii_f3.jpg'),(55,435,1031,1030),(255,255,255,255)); d=ImageDraw.Draw(im,'RGBA'); caption(d,'ВЫБИРАЙ ОТТЕНОК ПОД НАСТРОЕНИЕ',1150); im.convert('RGB').save(OUT/names[4],quality=96)
# 06: distinct real seats photo.
im=base(6); title(im,['ЗИМА?','НЕ ВОПРОС'], 'ПОЛНЫЙ ЗИМНИЙ ПАКЕТ'); frame(im,photo('agat_uni_v_iii_f2.jpg'),(55,435,1031,930),(255,255,255,255)); d=ImageDraw.Draw(im,'RGBA')
for i,(head,sub) in enumerate([('СИДЕНЬЯ','передние и задние'),('РУЛЬ','подогрев'),('СТЁКЛА','лобовое и заднее')]):
 x=68+i*324; d.rounded_rectangle((x,955,x+300,1095),radius=18,fill=(255,255,255,245),outline=(18,20,26,255),width=5); d.text((x+18,973),head,font=font(26),fill=(18,20,26,255)); d.text((x+18,1020),sub,font=font(17),fill=(18,20,26,255))
caption(d,'КОМФОРТ БЕЗ СЕЗОННЫХ ПАУЗ',1150); im.convert('RGB').save(OUT/names[5],quality=96)
# 07: distinct console detail photo; honest service comparison without invented price claims.
im=base(7); title(im,['СЧЁТ БЕЗ','СЮРПРИЗОВ'], 'CHANGAN UNI-V III  /  BMW 3  /  MERCEDES C'); frame(im,photo('agat_uni_v_iii_g6.jpg'),(55,435,1031,1030),(255,255,255,255)); d=ImageDraw.Draw(im,'RGBA'); caption(d,'СРАВНИМ РЕГЛАМЕНТ ТО ДО ПОКУПКИ',1150); im.convert('RGB').save(OUT/names[6],quality=96)
# preview, PDF, archive
files=[OUT/n for n in names]; sheet=Image.new('RGB',(4*270,2*370),(232,232,235)); sd=ImageDraw.Draw(sheet)
for i,p in enumerate(files):
 im=Image.open(p); im.thumbnail((250,333)); x=(i%4)*270+10; y=(i//4)*370+24; sheet.paste(im,(x,y)); sd.text((x,y-17),p.name[:25],fill=(15,18,25))
sheet.save(OUT/'Превью_Turbo_7_карточек.jpg',quality=94)
pdf=OUT/'CHANGAN_UNI-V_Turbo_7_карточек.pdf'; c=canvas.Canvas(str(pdf),pagesize=(540,720),pageCompression=1); c.setTitle('CHANGAN UNI-V III — ретро коллекционные карточки')
for p in files: c.drawImage(ImageReader(str(p)),0,0,width=540,height=720); c.showPage()
c.save()
with ZipFile(OUT/'CHANGAN_UNI-V_Turbo_JPG.zip','w',ZIP_DEFLATED) as z:
 for p in files: z.write(p,arcname=p.name)
print('Created turbo-inspired set:',len(files))
