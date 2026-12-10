# Board generator pipeline

These scripts produced the KiCad project in `../kicad` from a netlist written in Python.
They're kept so the board can be regenerated or changed the same way. You can also edit it
directly in KiCad, since the schematic and PCB are linked.

## Requirements
* KiCad 7.0: the `pcbnew` Python module and `kicad-cli`
* Java with [Freerouting](https://github.com/freerouting/freerouting) 1.9.0
* `xvfb-run`, to run Freerouting headless
* `rsvg-convert`, plus Python with numpy and Pillow (renders only)

## Paths
* Every script works relative to its own folder.
* Point `FR_JAR` at the Freerouting jar.
* `OUT` is where `make_outputs.sh` writes the project, fab files and docs (default: the repository root, i.e. `../kicad`, `../fabrication`, `../docs`).
* `lib/` is the source copy of the custom footprints (SCART, RCA, mini-DIN, Pico).
  `make_outputs.sh` copies it into the project.

## Order

1. **`gen_scart.py`** — the netlist, part placement, board outline (with the RCA notches) and
   net classes. It writes `scart_decoder.kicad_pcb` / `.kicad_pro` and `parts.json` (MPN, LCSC
   number and notes for each part).
2. **`fanout.py`** — pre-routes and locks what the autorouter struggles with:
   * power escape vias next to the TVP5150 and ADV7391 supply pins
   * QFN ground pins tied into the exposed pad
   * a via from every SMD ground pad down to the In1.Cu ground plane
3. **`pipeline.sh`** — runs steps 1–2, then:
   * exports a Specctra DSN, with In1.Cu as a power plane
   * runs Freerouting single-threaded
   * imports the session with `ses_import.py` (the built-in importer needs the GUI)
4. **`finish.py`** — adds ground pours on F.Cu, In2.Cu and B.Cu plus stitching vias, then places
   the silkscreen labels and reference designators.
5. **`make_outputs.sh`** — runs `finish.py`, then:
   * `gen_sch.py` writes the schematic from the routed PCB's nets and links each footprint to its symbol
   * `drc.py` checks the board
   * exports Gerbers and drills
   * `make_bom.py` writes the BOMs and CPL
   * exports the schematic PDF and the renders

Usage: `FR_JAR=/path/to/freerouting.jar ./pipeline.sh && ./make_outputs.sh`

`edge_keepout.py` adds temporary no-track strips along the board edges before the DSN export, so the
autorouter keeps copper at least 0.3 mm from the edge. `reroute_nets.py` rips up and re-routes chosen
nets with everything else locked, which is handy for small fixes without a full re-route.

`render.py` (quick matplotlib view of placement and routing) and `check_overlaps.py`
(courtyard and silkscreen clashes) were used while iterating.
