#!/bin/bash
# full regenerate -> fanout -> autoroute -> import

cd /home/claude/a2m6014/board
python3 gen_board.py | tail -1
python3 fanout.py a2m6014_video.kicad_pcb fanout.kicad_pcb 2>&1 | { grep -v swig || true; }
python3 - <<'PY' 2>&1 | { grep -v swig || true; }
import pcbnew
b = pcbnew.LoadBoard('/home/claude/a2m6014/board/fanout.kicad_pcb')
b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
pcbnew.ExportSpecctraDSN(b, '/home/claude/a2m6014/board/route/run.dsn')
PY
cd route && rm -f run.ses
timeout ${FR_TIMEOUT:-1500} xvfb-run -a java -jar /home/claude/tools/freerouting.jar -de run.dsn -do run.ses -mp ${FR_PASSES:-80} -mt 1 > run.log 2>&1 || true
grep -v "Picked up\|segment\|	at \|Caused\|CompletionException\|\.\.\. " run.log | grep "completed\|WARN There" | tail -3 | cut -c1-160
cd .. && python3 ses_import.py fanout.kicad_pcb route/run.ses routed.kicad_pcb 2>&1 | { grep -v swig || true; }
