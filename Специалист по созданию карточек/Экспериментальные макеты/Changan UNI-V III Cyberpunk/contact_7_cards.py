from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE=Path(__file__).resolve().parent
files=[HERE/n for n in ['01_обложка_актёр-первого-плана.jpg','02_235-hp_разгон-до-100.jpg','03_активный-спойлер.jpg','04_электронная-заслонка-выхлопа.jpg','05_подсветка-256-цветов.jpg','06_подогрев-сидений-руля-стёкол.jpg','07_сравнение-стоимости-ТО.jpg']]
w,h=360,480
out=Image.new('RGB',(w*4,h*2),(4,8,18)); d=ImageDraw.Draw(out)
for i,p in enumerate(files):
    im=Image.open(p); im.thumbnail((w-16,h-40),Image.Resampling.LANCZOS)
    x=(i%4)*w+8; y=(i//4)*h
    out.paste(im,(x,y+30)); d.text((x,y+7),f'{i+1:02d}  {p.name}',font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',17),fill='white')
out.save(HERE/'Серия_7_карточек.jpg',quality=93,optimize=True)
