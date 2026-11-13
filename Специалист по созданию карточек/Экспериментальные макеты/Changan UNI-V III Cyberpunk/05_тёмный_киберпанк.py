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
FONT_REG='/System/Library/Fonts/Supplemental/Arial.ttf'
FONT_BOLD='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
def font(size, face=8): return ImageFont.truetype(FONT_REG if face==5 else FONT_BOLD,size)
def tw(d,s,f):
 b=d.textbbox((0,0),s,font=f); return b[2]-b[0]
def centered(d,s,y,f,fill,x0=0,x1=W):
 d.text((x0+(x1-x0-tw(d,s,f))//2,y),s,font=f,fill=fill)
def rounded(d,box,r,fill,outline=None,width=1): d.rounded_rectangle(box,radius=r,fill=fill,outline=outline,width=width)

# Moody neon city scene. Cover the generated placeholder panels with a unified dark footer.
canvas=Image.open(BG).convert('RGBA').resize((W,H),Image.Resampling.LANCZOS)
fade=Image.new('RGBA',(W,H-1000),(5,8,18,0));pix=fade.load()
for y in range(H-1000):
 a=min(255,max(0,int(255*(y/90))))
 for x in range(W):pix[x,y]=(5,8,18,a)
canvas.alpha_composite(fade,(0,1000))
d=ImageDraw.Draw(canvas)
# Brand wordmark: remove its cream source background and render it in white directly on the scene.
ref=Image.open(SLIDE).convert('RGB')
brand=ref.crop((53,54,367,111)).convert('RGBA')
bp=brand.load()
for y in range(brand.height):
 for x in range(brand.width):
  r,g,b,a=bp[x,y]; lum=(r+g+b)//3
  alpha=max(0,min(255,int((215-lum)*1.9)))
  bp[x,y]=(239,243,249,alpha)
brand=brand.crop(brand.getchannel('A').getbbox())
brand.thumbnail((220,48),Image.Resampling.LANCZOS)
canvas.alpha_composite(brand,(55,42))
# Recolor only the dark portions of the approved dealer logo for a dark background; retain its red brand accent.
dealer=Image.open(DEALER).convert('RGBA').crop(Image.open(DEALER).getchannel('A').getbbox())
dp=dealer.load()
for y in range(dealer.height):
 for x in range(dealer.width):
  r,g,b,a=dp[x,y]
  if a==0: continue
  if r>g*1.35 and r>b*1.1: dp[x,y]=(235,42,92,a)
  else: dp[x,y]=(235,241,248,a)
dealer.thumbnail((230,42),Image.Resampling.LANCZOS)
canvas.alpha_composite(dealer,(W-56-dealer.width,45))
d=ImageDraw.Draw(canvas)
d.text((58,48),'CHANGAN',font=font(27,2),fill='#f4f7fa')
d.text((W-270,48),'АГАТ-АВТО',font=font(25,2),fill='#f4f7fa')
# A hairline separates the marks from the copy without adding a gray header block.
d.line((56,111,W-56,111),fill=(128,161,188,115),width=1)
# Quiet kicker, then the large emotional headline in a clean geometric family.
d.text((58,139),'CHANGAN UNI-V III  /  SPORT  /  2026',font=font(20,5),fill='#bbd6e7')
d.text((54,177),'ТЫ ОБ ЭТОМ',font=font(76,8),fill='#f4f7fa')
d.text((54,264),'МЕЧТАЛ В ДЕТСТВЕ.',font=font(64,8),fill='#f4f7fa')
# One neon technical badge; the number is the first readable product fact.
rounded(d,(58,365,405,490),20,'#101522',outline='#ff2d78',width=3)
d.line((58,385,58,470),fill='#ff2d78',width=7)
d.text((84,372),'235',font=font(74,8),fill='#f4f7fa')
d.text((269,404),'л.с.',font=font(31,2),fill='#34d9ff')
d.text((85,451),'2.0T  ·  390 Н·м  ·  8AT',font=font(19,5),fill='#cad9e7')
# Darken the real red paint to a deeper ruby tone while preserving the original car shape and details.
car=Image.open(CAR_PATH).convert('RGBA').crop(Image.open(CAR_PATH).convert('RGBA').getchannel('A').getbbox())
px=car.load()
for y in range(car.height):
 for x in range(car.width):
  r,g,b,a=px[x,y]
  if a>0 and r>g*1.32 and r>b*1.18:
   px[x,y]=(int(r*.70),int(g*.78),int(b*.86),a)
target_w=1010; car=car.resize((target_w,round(car.height*target_w/car.width)),Image.Resampling.LANCZOS)
a=car.getchannel('A'); x=(W-target_w)//2; y=568
halo=Image.new('RGBA',car.size,'#26c9ee');halo.putalpha(a.filter(ImageFilter.GaussianBlur(20)).point(lambda v:int(v*.20)))
shadow=Image.new('RGBA',car.size,'#050711');shadow.putalpha(a.filter(ImageFilter.GaussianBlur(15)).point(lambda v:int(v*.42)))
canvas.alpha_composite(halo,(x,y));canvas.alpha_composite(shadow,(x+4,y+10));canvas.alpha_composite(car,(x,y))
d=ImageDraw.Draw(canvas)
# Two neon panels, with short supporting copy and matching visual weight.
rounded(d,(42,1035,532,1190),18,'#0c1220',outline='#ed3d84',width=2)
d.text((66,1055),'АКТИВНЫЙ СПОЙЛЕР',font=font(27,2),fill='#f4f7fa')
d.text((66,1100),'и электронная заслонка выхлопа',font=font(18,5),fill='#c4d4e1')
rounded(d,(554,1035,1044,1190),18,'#0c1220',outline='#28c9eb',width=2)
d.text((578,1055),'256 ЦВЕТОВ',font=font(29,2),fill='#f4f7fa')
d.text((578,1100),'атмосферной подсветки',font=font(18,5),fill='#c4d4e1')
# Purchase details are part of the same dark composition; CTA remains a slim neon outline.
d.line((56,1225,W-56,1225),fill=(128,161,188,100),width=1)
d.text((58,1250),'АВТО ПОД ЗАКАЗ',font=font(23,2),fill='#34d9ff')
d.text((58,1287),'Срок поставки, доставка, кредит и трейд-ин —',font=font(19,5),fill='#f0f4f7')
d.text((58,1316),'уточняем до оформления в чате.',font=font(19,5),fill='#f0f4f7')
rounded(d,(765,1265,1028,1343),16,'#0c1220',outline='#ed3d84',width=2)
centered(d,'ЧАТ  →',1285,font(23,2),'#ffffff',765,1028)
canvas.convert('RGB').save(HERE/'06_тёмный_киберпанк.jpg',quality=95,optimize=True)
print(HERE/'06_тёмный_киберпанк.jpg')
