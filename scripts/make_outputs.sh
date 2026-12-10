#!/bin/bash
# routed.kicad_pcb -> finished board, schematic, DRC, fab files, BOM/CPL, renders
# (into $OUT, default: the repository root)
B="$(cd "$(dirname "$0")" && pwd)"; O="${OUT:-$(cd "$B/.." && pwd)}"
mkdir -p "$O/kicad/lib" "$O/fabrication/gerbers" "$O/docs" /tmp/rend
cd "$B"
python3 finish.py routed.kicad_pcb final.kicad_pcb 2>&1 | { grep -v swig || true; }
cp final.kicad_pcb "$O/kicad/scart_decoder.kicad_pcb"
cp scart_decoder.kicad_pro "$O/kicad/"
rm -rf "$O/kicad/lib/scart_decoder.pretty"; cp -r lib/scart_decoder.pretty "$O/kicad/lib/"
cat > "$O/kicad/fp-lib-table" <<'T'
(fp_lib_table
  (version 7)
  (lib (name "scart_decoder")(type "KiCad")(uri "${KIPRJMOD}/lib/scart_decoder.pretty")(options "")(descr "SCART, RCA, mini-DIN and Pico footprints for this board"))
)
T
python3 gen_sch.py "$O/kicad/scart_decoder.kicad_pcb" parts.json "$O/kicad/scart_decoder.kicad_sch" 2>&1 | { grep -v swig || true; } | tail -1
python3 drc.py "$O/kicad/scart_decoder.kicad_pcb" lib_footprint_issues 2>&1 | { grep -v swig || true; } | head -3
mv "$O/kicad/scart_decoder_drc.rpt" "$B/route/" 2>/dev/null
cd "$O"
rm -f fabrication/gerbers/*
kicad-cli pcb export gerbers --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask -o fabrication/gerbers/ kicad/scart_decoder.kicad_pcb >/dev/null 2>&1
kicad-cli pcb export drill --format excellon --excellon-separate-th --excellon-units mm -o fabrication/gerbers/ kicad/scart_decoder.kicad_pcb >/dev/null 2>&1
rm -f fabrication/scart_decoder_gerbers.zip; (cd fabrication/gerbers && zip -q ../scart_decoder_gerbers.zip *)
python3 "$B/make_bom.py" kicad/scart_decoder.kicad_pcb "$B/parts.json" fabrication 2>&1 | { grep -v swig || true; }
kicad-cli sch export pdf -o docs/scart_decoder_schematic.pdf kicad/scart_decoder.kicad_sch >/dev/null 2>&1
for L in F.Cu F.Mask F.Silkscreen B.Cu B.Mask B.Silkscreen Edge.Cuts; do
  kicad-cli pcb export svg --layers $L,Edge.Cuts --black-and-white --page-size-mode 2 --exclude-drawing-sheet -o /tmp/rend/$L.svg kicad/scart_decoder.kicad_pcb >/dev/null 2>&1
  rsvg-convert -d 600 -p 600 -b white /tmp/rend/$L.svg -o /tmp/rend/$L.png
done
O="$O" python3 - <<'PY'
import os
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
    im.save(os.path.join(os.environ['O'], 'docs', f'render_{side}.png'))
print('renders ok')
PY
