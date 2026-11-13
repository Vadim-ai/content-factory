from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from zipfile import ZipFile, ZIP_DEFLATED
import math

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
SRC=ROOT/'00 Заказы/Агат-Changan__26.10.2026/02 Слайды/Светлый/UNI-V III/Спорт 2026/Глубокий чёрный'
W,H=1086,1448
BG=(8,11,19,255); PANEL=(15,21,32,255); WHITE=(247,249,252,255); MUTED=(163,175,193,255)
CYAN=(53,221,255,255); PINK=(255,48,130,255); LINE=(53,221,255,100)
FONT='/System/Library/Fonts/Avenir Next.ttc'
def ft(s,face=2): return ImageFont.truetype(FONT,s,index=face)
def txt(d,xy,s,size,color=WHITE,face=2): d.text(xy,s,font=ft(size,face),fill=color)
def tracked(d,x,y,s,size,color,space=3):
    f=ft(size,5)
    for ch in s: d.text((x,y),ch,font=f,fill=color); x+=d.textlength(ch,font=f)+space
def fit(d,xy,s,maxw,size,color=WHITE,face=2):
    f=ft(size,face)
    while d.textbbox((0,0),s,font=f)[2]>maxw and size>16: size-=1; f=ft(size,face)
    d.text(xy,s,font=f,fill=color)
def base(n):
    im=Image.new('RGBA',(W,H),BG)
    # restrained vertical color fog; no AI imagery is used in the vehicle or its environment
    fog=Image.new('RGBA',(W,H),(0,0,0,0)); fd=ImageDraw.Draw(fog)
    fd.ellipse((-230,340,360,950),fill=(15,100,145,32)); fd.ellipse((760,690,1340,1270),fill=(130,18,70,23))
    fog=fog.filter(ImageFilter.GaussianBlur(100)); im.alpha_composite(fog)
    d=ImageDraw.Draw(im,'RGBA')
    d.line((42,32,1044,32),fill=(255,255,255,24),width=2)
    # cropped corner markers focus the eye while leaving photographs untouched
    d.line((42,74,42,115),fill=CYAN,width=4); d.line((42,74,87,74),fill=CYAN,width=4)
    d.line((1044,1330,1044,1374),fill=PINK,width=4); d.line((1000,1374,1044,1374),fill=PINK,width=4)
    tracked(d,58,48,'CHANGAN  /  UNI-V III',20,WHITE,2)
    d.text((795,47),'АГАТ-АВТО',font=ft(20),fill=WHITE)
    # progress line
    for i in range(7): d.rounded_rectangle((58+i*28,1396,78+i*28,1402),radius=3,fill=PINK if i==n-1 else (122,143,164,115))
    d.text((980,1377),f'{n:02d} / 07',font=ft(17,5),fill=MUTED)
    return im

def photo_crop(file, box):
    im=Image.open(SRC/file).convert('RGB').crop(box)
    return im

def panel(im,photo,box,fit_mode='contain',edge=CYAN):
    x1,y1,x2,y2=box; w=x2-x1; h=y2-y1
    # soft neon halo is outside the photo frame; vehicle pixels remain unmodified
    glow=Image.new('RGBA',(W,H),(0,0,0,0)); gd=ImageDraw.Draw(glow)
    gd.rounded_rectangle((x1-2,y1-2,x2+2,y2+2),radius=25,outline=(edge[0],edge[1],edge[2],110),width=5)
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(13)))
    d=ImageDraw.Draw(im,'RGBA'); d.rounded_rectangle(box,radius=22,fill=PANEL,outline=(edge[0],edge[1],edge[2],200),width=2)
    inner=(x1+8,y1+8,x2-8,y2-8); iw,ih=inner[2]-inner[0],inner[3]-inner[1]
    if fit_mode=='cover': p=ImageOps.fit(photo,(iw,ih),method=Image.Resampling.LANCZOS)
    else:
        p=photo.copy(); p.thumbnail((iw,ih),Image.Resampling.LANCZOS)
        # visually neutral fill only around the approved source photo
        bg=Image.new('RGB',(iw,ih),(230,229,224)); bg.paste(p,((iw-p.width)//2,(ih-p.height)//2)); p=bg
    im.alpha_composite(p.convert('RGBA'),(inner[0],inner[1]))
def pill(d,xy,label,accent=CYAN):
    x,y=xy; d.rounded_rectangle((x,y,x+260,y+48),radius=12,fill=(accent[0],accent[1],accent[2],24),outline=accent,width=2); txt(d,(x+15,y+8),label,18,WHITE,2)
def save(im,n):
    names={1:'01_Обложка.jpg',2:'02_Динамика.jpg',3:'03_Активный_спойлер.jpg',4:'04_Звук_выхлопа.jpg',5:'05_Атмосферная_подсветка.jpg',6:'06_Подогрев.jpg',7:'07_Сравнение_ТО.jpg'}
    im.convert('RGB').save(OUT/names[n],quality=96,optimize=True)

# Source crops are taken from the approved black-color Changan dealer slide set. No generative vehicle imagery.
hero=photo_crop('01A_обложка.jpg',(35,290,1051,960))
rear=photo_crop('02_почему.jpg',(551,350,1029,724))
interior=photo_crop('04_салон.jpg',(91,278,995,592))
seats=photo_crop('02_почему.jpg',(58,831,534,1202))
cockpit=photo_crop('02_почему.jpg',(551,831,1028,1202))

# 1 — emotional cover with a wide source-photo window.
im=base(1); d=ImageDraw.Draw(im,'RGBA'); tracked(d,60,115,'SPORT  /  2026',21,CYAN,4)
txt(d,(54,158),'ТЫ АКТЁР',80,WHITE,0); fit(d,(54,252),'ПЕРВОГО ПЛАНА',970,73,PINK,0)
panel(im,hero,(48,367,1038,1060),'contain',PINK); d=ImageDraw.Draw(im,'RGBA')
txt(d,(61,1103),'2.0T',41,WHITE,0); d.line((248,1110,248,1184),fill=CYAN,width=3)
txt(d,(285,1103),'235 л.с.',41,WHITE,0); d.line((570,1110,570,1184),fill=PINK,width=3)
txt(d,(606,1103),'8AT',41,WHITE,0); txt(d,(62,1170),'ЧЁРНЫЙ МЕТАЛЛИК  ·  UNI-V III SPORT',20,MUTED,5)
save(im,1)

# 2 — clean benchmark-style spec screen: large numerals and exact official values.
im=base(2); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'ХАРАКТЕР',21,CYAN,4); txt(d,(55,148),'ЦИФРЫ, КОТОРЫЕ',54,WHITE,0); txt(d,(55,210),'ЧУВСТВУЮТСЯ',54,PINK,0)
panel(im,hero,(58,305,1028,808),'contain',CYAN); d=ImageDraw.Draw(im,'RGBA')
for x,label,val,sub,color in [(58,'МОЩНОСТЬ','235','л.с.',PINK),(555,'РАЗГОН','6,3','с до 100 км/ч',CYAN)]:
    d.rounded_rectangle((x,855,x+472,1120),radius=22,fill=PANEL,outline=color,width=2)
    txt(d,(x+26,874),label,20,MUTED,5); txt(d,(x+24,917),val,112,WHITE,0); txt(d,(x+245,968),sub,25,color,2)
txt(d,(63,1170),'2.0T',28,WHITE,2); txt(d,(274,1170),'390 Н·м',28,WHITE,2); txt(d,(608,1170),'8AT  /  FWD',28,WHITE,2)
save(im,2)

# 3 — rear photograph supports the actual active-spoiler feature; no simulated bodywork.
im=base(3); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'АЭРОДИНАМИКА',21,CYAN,4); fit(d,(55,149),'СПОЙЛЕР ВЫХОДИТ НА СЦЕНУ',970,54,WHITE,0)
panel(im,rear,(58,285,1028,865),'cover',PINK); d=ImageDraw.Draw(im,'RGBA')
txt(d,(62,920),'АКТИВНЫЙ СПОЙЛЕР',39,WHITE,0); d.line((62,982,1025,982),fill=CYAN,width=3)
txt(d,(62,1023),'Выразительная деталь спортивной версии.',27,MUTED,5)
txt(d,(62,1081),'Управляет потоком воздуха на скорости.',27,MUTED,5)
# simple focus bars, no arrows that imply unverified mechanisms
for x in (62,84,106): d.rounded_rectangle((x,1180,x+8,1250),radius=4,fill=CYAN)
save(im,3)

# 4 — exhaust system detail is communicated with a real rear photo + precise copy.
im=base(4); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'ХАРАКТЕР ЗВУКА',21,PINK,4); txt(d,(55,149),'ЗВУЧИТ',70,WHITE,0); txt(d,(55,228),'ПО-ТВОЕМУ',70,CYAN,0)
panel(im,rear,(58,360,1028,890),'cover',CYAN); d=ImageDraw.Draw(im,'RGBA')
txt(d,(62,950),'ЭЛЕКТРОННАЯ ЗАСЛОНКА',31,WHITE,0); txt(d,(62,1000),'ВЫХЛОПНОЙ СИСТЕМЫ',29,WHITE,0)
# abstract sound waveform, below photo; not presented as a vehicle component
for i,x in enumerate(range(63,700,24)):
    hh=12+int(30*abs(math.sin(i*.8))); d.rounded_rectangle((x,1157-hh,x+8,1157+hh),radius=4,fill=PINK if i%4==0 else CYAN)
save(im,4)

# 5 — interior photo cropped from supplied official slide; restrained palette accents.
im=base(5); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'АТМОСФЕРА САЛОНА',21,CYAN,4); fit(d,(55,148),'256 ЦВЕТОВ',970,83,WHITE,0)
panel(im,interior,(58,300,1028,790),'cover',PINK); d=ImageDraw.Draw(im,'RGBA')
txt(d,(61,852),'ПОДСТРОЙ НАСТРОЕНИЕ',39,WHITE,0); txt(d,(61,910),'Атмосферная подсветка салона',25,MUTED,5)
colors=[(41,218,255,255),(52,120,255,255),(150,68,255,255),(255,48,130,255),(255,133,60,255)]
for i,c in enumerate(colors):
    x=62+i*184; d.rounded_rectangle((x,1000,x+142,1022),radius=10,fill=c)
d.text((62,1072),'256 оттенков — акцент на деталях интерьера.',font=ft(23,5),fill=WHITE)
save(im,5)

# 6 — benchmark-style grid; two real supplied interior photos, copy is kept below images.
im=base(6); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'КОМФОРТ В ХОЛОДНЫЙ СЕЗОН',19,CYAN,3); fit(d,(55,147),'ТЕПЛО ТАМ, ГДЕ НУЖНО',980,51,WHITE,0)
panel(im,seats,(58,255,528,730),'cover',CYAN); panel(im,cockpit,(558,255,1028,730),'cover',PINK); d=ImageDraw.Draw(im,'RGBA')
rows=[('01','СИДЕНЬЯ','передние и задние'),('02','РУЛЬ','подогрев'),('03','СТЁКЛА','лобовое и заднее')]
for i,(num,title,desc) in enumerate(rows):
    y=785+i*143; d.rounded_rectangle((58,y,1028,y+112),radius=17,fill=PANEL,outline=(255,255,255,36),width=2)
    txt(d,(82,y+25),num,30,CYAN if i!=1 else PINK,0); txt(d,(170,y+15),title,27,WHITE,0); txt(d,(170,y+56),desc,21,MUTED,5)
save(im,6)

# 7 — comparison teaser; the mirror is a vector motif, not a generated car or claimed price fact.
im=base(7); d=ImageDraw.Draw(im,'RGBA'); tracked(d,58,100,'ВЛАДЕНИЕ БЕЗ СЮРПРИЗОВ',19,CYAN,3); txt(d,(55,151),'СНАЧАЛА СЧИТАЕМ.',57,WHITE,0); txt(d,(55,218),'ПОТОМ СРАВНИВАЕМ.',53,PINK,0)
panel(im,hero,(58,335,1028,830),'contain',CYAN); d=ImageDraw.Draw(im,'RGBA')
# schematic rear-view mirror with rival headlights as abstract light marks, not photo-real cars
x1,y1,x2,y2=210,885,876,1095
d.rounded_rectangle((x1,y1,x2,y2),radius=60,fill=(18,24,36,255),outline=(132,149,169,255),width=6)
d.rounded_rectangle((x1+24,y1+23,x2-24,y2-24),radius=45,fill=(6,12,24,255),outline=CYAN,width=2)
# intentionally abstract paired headlights in mirror
for cx,co in [(390,CYAN),(690,PINK)]:
    d.ellipse((cx-64,951,cx-8,1007),outline=co,width=5); d.ellipse((cx+14,951,cx+70,1007),outline=co,width=5)
    d.line((cx-80,1018,cx+85,1018),fill=(co[0],co[1],co[2],150),width=3)
txt(d,(278,1110),'BMW 3',21,MUTED,5); txt(d,(605,1110),'MERCEDES C',21,MUTED,5)
txt(d,(62,1184),'Сверим регламент и стоимость ТО до покупки.',24,WHITE,5)
txt(d,(62,1230),'Без обещаний неподтверждённых цифр.',19,MUTED,5)
save(im,7)

# Contact sheet with all cards for quick designer review.
thumbs=[]
files=sorted(OUT.glob('0*.jpg'))
for fpath in files:
    im=Image.open(fpath); im.thumbnail((260,347),Image.Resampling.LANCZOS); thumbs.append((fpath.name,im.copy()))
sheet=Image.new('RGB',(4*280,2*390),(230,232,236)); sd=ImageDraw.Draw(sheet)
for i,(name,im) in enumerate(thumbs):
    x=(i%4)*280+10; y=(i//4)*390+26; sheet.paste(im,(x,y)); sd.text((x,y-18),name,fill=(24,30,40))
sheet.save(OUT/'Превью_7_карточек.jpg',quality=93)

pdf=OUT/'CHANGAN_UNI-V_7_карточек_реальные-фото.pdf'; c=canvas.Canvas(str(pdf),pagesize=(540,720),pageCompression=1); c.setTitle('CHANGAN UNI-V III — 7 карточек, отбор по бенчмаркам'); c.setAuthor('Агат-Авто')
for fpath in files:
    c.drawImage(ImageReader(str(fpath)),0,0,width=540,height=720); c.showPage()
c.save()
with ZipFile(OUT/'CHANGAN_UNI-V_7_карточек_JPG.zip','w',ZIP_DEFLATED) as z:
    for fpath in files: z.write(fpath,arcname=fpath.name)
print('Generated',len(files),'cards in',OUT)
