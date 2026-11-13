from PIL import Image, ImageDraw
from pathlib import Path
p=Path('00 Заказы/Агат-Changan__26.10.2026/02 Слайды/Светлый/UNI-V III/Спорт 2026/Глубокий чёрный')
files=sorted(p.glob('*.jpg'))
w,h=320,430
out=Image.new('RGB',(w*4,h*((len(files)+3)//4)),(10,12,20))
d=ImageDraw.Draw(out)
for i,f in enumerate(files):
 im=Image.open(f); im.thumbnail((w-10,h-38))
 x=(i%4)*w+5; y=(i//4)*h
 out.paste(im,(x,y+25)); d.text((x,y+5),f.name,fill='white')
out.save('Специалист по созданию карточек/Экспериментальные макеты/Changan UNI-V III Cyberpunk/refs_dark.jpg')
