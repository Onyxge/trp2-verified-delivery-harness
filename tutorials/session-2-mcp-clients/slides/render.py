"""Render chosen slides of a deck to PNG with macOS Quick Look: python render.py deck.pptx outdir [n ...]"""
import subprocess, sys, pathlib, tempfile, shutil
from pptx import Presentation
deck, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
total = len(Presentation(deck).slides)
wanted = [int(n) for n in sys.argv[3:]] or list(range(1, total + 1))
tmp = pathlib.Path(tempfile.mkdtemp())
for n in wanted:
    p = Presentation(deck); ids = p.slides._sldIdLst
    for i, sid in reversed(list(enumerate(list(ids), start=1))):
        if i != n: ids.remove(sid)
    f = tmp / f"slide-{n:02d}.pptx"; p.save(f)
    subprocess.run(["qlmanage", "-t", "-s", "1600", "-o", str(tmp), str(f)], capture_output=True)
    shutil.move(tmp / f"slide-{n:02d}.pptx.png", out / f"slide-{n:02d}.png")
    print(out / f"slide-{n:02d}.png")
