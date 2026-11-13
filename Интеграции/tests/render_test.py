#!/usr/bin/env python3
"""Эталонный рендер генератора слайдов (CPO 13.11). Перед и после ЛЮБОЙ правки slides_v3.py / banner.py:
  source "Интеграции/браузер/env.sh" && python3 Интеграции/tests/render_test.py          # сравнить с эталоном (exit 1 = отличается)
  … render_test.py --update   # обновить эталон — только когда изменение внешнего вида намеренное (и закоммитить)
Эталон: 1 позиция TENET (ref_models.json) × 2 темы × все слайды, сравнение по пикселям (порог 0,5 %)."""
import subprocess, sys, shutil, tempfile
from pathlib import Path
from PIL import Image, ImageChops
T = Path(__file__).resolve().parent; ROOT = T.parent.parent
GEN = ROOT / "Специалист по созданию карточек" / "Генератор слайдов" / "slides_v3.py"
REF = T / "ref"
def render(out):
    r = subprocess.run([sys.executable, str(GEN), str(out), str(T / "ref_models.json")], capture_output=True, text=True, timeout=900)
    if r.returncode: sys.exit("рендер упал: " + (r.stderr or r.stdout)[-800:])
    return sorted(p for p in Path(out).rglob("*.jpg"))
def key(p, base): return str(p.relative_to(base))
tmp = Path(tempfile.mkdtemp()); files = render(tmp)
if "--update" in sys.argv:
    shutil.rmtree(REF, ignore_errors=True); REF.mkdir()
    for p in files:
        q = REF / key(p, tmp).replace("/", "__"); Image.open(p).convert("RGB").resize((362, 483)).save(q.with_suffix(".png"))
    print(f"эталон обновлён: {len(files)} слайдов"); sys.exit(0)
bad, n = [], 0
for p in files:
    q = (REF / key(p, tmp).replace("/", "__")).with_suffix(".png")
    if not q.exists(): bad.append(f"нет эталона: {q.name}"); continue
    a = Image.open(p).convert("RGB").resize((362, 483)); b = Image.open(q).convert("RGB")
    diff = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    share = sum(diff.histogram()[255:]) / (362 * 483); n += 1
    if share > 0.005: bad.append(f"{q.name}: отличается {share:.1%}")
print(f"сравнено {n} слайдов, отличий {len(bad)}"); [print(" -", b) for b in bad]
sys.exit(1 if bad else 0)
