#!/bin/bash
# generate -> fanout -> autoroute (Freerouting) -> import.  Run from anywhere.
B="$(cd "$(dirname "$0")" && pwd)"
FR_JAR="${FR_JAR:-/home/claude/tools/freerouting.jar}"
cd "$B"
mkdir -p route
python3 gen_scart.py 2>&1 | { grep -v swig || true; } | tail -1
python3 fanout.py scart_decoder.kicad_pcb fanout.kicad_pcb 2>&1 | { grep -v swig || true; }
B="$B" python3 - <<'PY' 2>&1 | { grep -v swig || true; }
import os, sys, pcbnew
sys.path.insert(0, os.environ['B'])
from edge_keepout import add_edge_keepouts
b = pcbnew.LoadBoard(os.path.join(os.environ['B'], 'fanout.kicad_pcb'))
add_edge_keepouts(b)                       # keep tracks and vias off the board edges (DSN only)
b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
pcbnew.ExportSpecctraDSN(b, os.path.join(os.environ['B'], 'route', 'run.dsn'))
PY
cd route && rm -f run.ses
timeout ${FR_TIMEOUT:-1500} xvfb-run -a java -jar "$FR_JAR" -de run.dsn -do run.ses -mp ${FR_PASSES:-80} -mt 1 > run.log 2>&1 || true
grep "completed" run.log | tail -2 | cut -c1-160
cd .. && python3 ses_import.py fanout.kicad_pcb route/run.ses routed.kicad_pcb 2>&1 | { grep -v swig || true; }
