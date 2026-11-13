import sys,glob
from PIL import Image
d=sys.argv[1]; fs=sorted(glob.glob(d+'/*.jpg')); W,H=362,483
m=Image.new('RGB',(W*5,H*2),'white')
for i,f in enumerate(fs): m.paste(Image.open(f).resize((W,H)),((i%5)*W,(i//5)*H))
m.save(sys.argv[2],quality=85)
