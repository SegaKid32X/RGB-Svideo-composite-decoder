# Board generator pipeline

These scripts produced the KiCad project in `../kicad` from a netlist written in Python.
They're kept so the board can be regenerated or changed in the same way. Normal edits can
also be made directly in KiCad: the schematic and PCB are linked.

**Requirements:** KiCad 7.0 (the `pcbnew` Python module and `kicad-cli`), Java with
[Freerouting](https://github.com/freerouting/freerouting) 1.9.0, `xvfb-run` for running
Freerouting headless, `rsvg-convert`, and Python with numpy and Pillow (renders only).

**Paths:** these are hard-coded to the machine the board was built on (`/home/claude/...`).
Edit `B=`, `O=`, the Freerouting jar path in `pipeline.sh`, and the paths inside the inline
Python blocks before running.

## Order

1. **`gen_board.py`** — the netlist, part placement, board outline and net classes. It writes
   `a2m6014_video.kicad_pcb` / `.kicad_pro` plus `parts.json` (MPN, LCSC and notes per part).
2. **`fanout.py`** — pre-routes and locks what the autorouter struggles with:
   * power escape vias next to the TVP5150/ADV7391 supply pins
   * QFN ground pins tied into the exposed pad
   * a via for every SMD ground pad down to the In1.Cu ground plane
3. **`pipeline.sh`** — runs steps 1–2, then:
   * exports a Specctra DSN (In1.Cu as a power plane)
   * runs Freerouting single-threaded
   * imports the session with `ses_import.py` (the built-in importer needs the GUI)
4. **`finish.py`** — adds ground pours on F.Cu, In2.Cu and B.Cu, plus stitching vias, then
   places the silkscreen labels and reference designators.
5. **`make_outputs.sh`** — runs the rest:
   * `finish.py`
   * sets the footprint library IDs
   * `gen_sch.py` writes the schematic from the routed PCB's nets and links each footprint to its symbol
   * `drc.py`
   * Gerbers/drills, `make_bom.py` (BOMs + CPL), the schematic PDF and the renders

`render.py` is a quick matplotlib view of placement and routing, used while iterating.
