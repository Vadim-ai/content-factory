from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from PIL import Image

HERE = Path(__file__).resolve().parent
FILES = [
    '01_обложка_актёр-первого-плана.jpg',
    '02_235-hp_разгон-до-100.jpg',
    '03_активный-спойлер.jpg',
    '04_электронная-заслонка-выхлопа.jpg',
    '05_подсветка-256-цветов.jpg',
    '06_подогрев-сидений-руля-стёкол.jpg',
    '07_сравнение-стоимости-ТО.jpg',
]
OUTPUT = HERE / 'Changan_UNI-V_киберпанк_7-карточек.pdf'
PAGE_W, PAGE_H = 540, 720  # 3:4, same aspect ratio as the marketplace images

c = canvas.Canvas(str(OUTPUT), pagesize=(PAGE_W, PAGE_H), pageCompression=1)
c.setTitle('CHANGAN UNI-V III - серия из 7 карточек')
c.setAuthor('Агат-Авто')
c.setSubject('Экспериментальная серия карточек для маркетплейса')

for name in FILES:
    path = HERE / name
    with Image.open(path) as im:
        if im.size != (1086, 1448):
            raise ValueError(f'Unexpected image size for {name}: {im.size}')
    c.drawImage(ImageReader(str(path)), 0, 0, width=PAGE_W, height=PAGE_H, preserveAspectRatio=False, mask='auto')
    c.showPage()

c.save()
print(OUTPUT)
