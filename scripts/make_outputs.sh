#!/bin/bash
# routed.kicad_pcb -> finished board, schematic, DRC, fab files, BOM/CPL, renders
B=/home/claude/a2m6014/board; O=/home/claude/a2m6014/out
cd $B
python3 finish.py routed.kicad_pcb final.kicad_pcb 2>&1 | { grep -v swig || true; }
python3 - <<'PY' 2>&1 | { grep -v swig || true; }
import pcbnew, json
parts = {p['ref']: p for p in json.load(open('/home/claude/a2m6014/board/parts.json'))}
b = pcbnew.LoadBoard('/home/claude/a2m6014/board/final.kicad_pcb')
for f in b.GetFootprints():
    lib, name = parts[f.GetReference()]['fp'].split(':'); f.SetFPID(pcbnew.LIB_ID(lib, name))
b.Save('/home/claude/a2m6014/out/kicad/a2m6014_video.kicad_pcb')
PY
cp a2m6014_video.kicad_pro $O/kicad/
python3 gen_sch.py $O/kicad/a2m6014_video.kicad_pcb parts.json $O/kicad/a2m6014_video.kicad_sch 2>&1 | { grep -v swig || true; } | tail -1
python3 drc.py $O/kicad/a2m6014_video.kicad_pcb lib_footprint_issues 2>&1 | { grep -v swig || true; } | head -3
mv $O/kicad/a2m6014_video_drc.rpt $B/route/ 2>/dev/null
cd $O
mkdir -p gerbers
kicad-cli pcb export gerbers --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask -o gerbers/ kicad/a2m6014_video.kicad_pcb >/dev/null 2>&1
kicad-cli pcb export drill --format excellon --excellon-separate-th --excellon-units mm -o gerbers/ kicad/a2m6014_video.kicad_pcb >/dev/null 2>&1
rm -f a2m6014_video_gerbers.zip; (cd gerbers && zip -q ../a2m6014_video_gerbers.zip *.g* *.drl)
python3 $B/make_bom.py kicad/a2m6014_video.kicad_pcb $B/parts.json . 2>&1 | { grep -v swig || true; }
kicad-cli sch export pdf -o a2m6014_schematic.pdf kicad/a2m6014_video.kicad_sch >/dev/null 2>&1
mkdir -p /tmp/rend
for L in F.Cu F.Mask F.Silkscreen B.Cu B.Mask B.Silkscreen Edge.Cuts; do
  kicad-cli pcb export svg --layers $L,Edge.Cuts --black-and-white --page-size-mode 2 --exclude-drawing-sheet -o /tmp/rend/$L.svg kicad/a2m6014_video.kicad_pcb >/dev/null 2>&1
  rsvg-convert -d 600 -p 600 -b white /tmp/rend/$L.svg -o /tmp/rend/$L.png
done
python3 - <<'PY'
from PIL import Image
import numpy as np
def m(n): return np.asarray(Image.open(f'/tmp/rend/{n}.png').convert('L')).astype(float) < 128
for side, cu, mask, silk in (('top', 'F.Cu', 'F.Mask', 'F.Silkscreen'), ('bottom', 'B.Cu', 'B.Mask', 'B.Silkscreen')):
    C, M, S, E = m(cu), m(mask), m(silk), m('Edge.Cuts')
    img = np.zeros(C.shape + (3,)); img[:] = (18, 74, 38)
    img[C & ~M] = (40, 110, 55); img[M] = (95, 95, 85); img[C & M] = (214, 176, 92)
    img[S & ~M] = (240, 240, 235); img[E] = (230, 230, 220)
    im = Image.fromarray(img.astype('uint8'))
    if side == 'bottom': im = im.transpose(Image.FLIP_LEFT_RIGHT)
    im.save(f'/home/claude/a2m6014/out/render_{side}.png')
print('renders ok')
PY
ls -la $O
