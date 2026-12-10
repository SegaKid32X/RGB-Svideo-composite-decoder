# A2M6014 (AppleColor RGB) internal composite / S‑Video board — rev 1.0

![Top render](docs/render_top.png)

An internal mod board for the Apple IIgs AppleColor RGB monitor (A2M6014, Mitsubishi chassis).
It adds a composite input and an S‑Video input while the IIgs input keeps working. The board
sits **in series with the 9‑pin RGB harness that feeds CRT‑board connector C1**. It switches
the monitor between the IIgs and the decoded video, either automatically or from a panel switch.

```
CVBS ─┐                     BT.656 8-bit              analog RGB (75 Ω, 0.7 V)
      ├─ TVP5150AM1 ─────────────────────── ADV7391 ── LC filter ─┐
Y/C ──┘   (decoder)    HSYNC/VSYNC → XOR → csync ─────────────────┤ SN74CBT3257  ── AHCT125 (sync) ── J2 → CRT board C1
                                                                  │  2:1 switch
IIgs 15-pin harness  ── J1 ── R,G,B,CSYNC ────────────────────────┘
                                  Raspberry Pi Pico: I2C set-up, IIgs-sync detect, switch, LEDs
Power: monitor B3 rail (9–22 V) → AP63205 5 V buck → TLV755 LDOs (3.3 V digital, 3.3 V analog, 1.8 V)
```

## Status — read this first

**This board has not been built or tested on a real monitor.** What has been checked:

* **Layout:** 4‑layer, 108 × 69 mm. Fully routed, with 0 DRC errors and 0 unconnected pads.
* **Schematic vs. PCB:** the schematic is generated from the routed PCB. Its exported netlist
  matches the PCB on all 372 connected pins.
* **Pinouts:** every IC pinout was checked against its datasheet. The drill file hit count
  matches the board (429 holes).
* **Firmware:** run against mocked hardware to check the source switching, polarity logic
  and register sequence.

Things that still need checking on the real monitor:

1. **B3 voltage.** Taken from the schematic, not measured. Measure it before connecting anything (see Install, step 1).
2. **HSYNC_START (picture position).** The default `0x8A` is an estimate that compensates
   the ADV7391's ~3 µs pipeline delay. Expect to tune it by a few steps.
3. **Sync input loading.** The schematic value for the sync input resistor (R643) was hard to
   read. Measure the resistance from C1 pin 1 to ground; it should be in the kΩ range (see Install, step 2).
4. **50 Hz PAL sources.** Untested. The monitor's vertical hold may or may not reach 50 Hz.
   NTSC, 240p consoles and PAL‑60 are the expected use.

Treat the first board as a prototype.

## Files

| Path | What |
|---|---|
| `kicad/` | KiCad 7 project: PCB, generated schematic, project rules, Pico footprint library |
| `fabrication/a2m6014_video_gerbers.zip` | Gerbers + Excellon drills (4 layers) |
| `fabrication/BOM_JLC.csv`, `fabrication/CPL_JLC.csv` | JLCPCB assembly BOM and placement (SMT parts only) |
| `fabrication/BOM_full.csv` | Every part with MPN, notes, and SMT / hand‑solder flag |
| `docs/a2m6014_schematic.pdf` | Schematic (net‑label style, grouped by function) |
| `firmware/main.py` | MicroPython firmware for the Pico |
| `docs/render_top.png`, `docs/render_bottom.png` | Board renders |
| `scripts/` | The generator pipeline used to build the board (see `scripts/README.md`) |

## Ordering

**PCB:** 4 layers, 1.6 mm, standard JLC stack‑up. The smallest drill is a **0.2 mm via**, used
in the QFN thermal pad and nine escape vias. JLC's 4‑layer default minimum covers it. ENIG
finish is nicer for the 0.5 mm‑pitch parts; HASL works.

**Assembly:** upload `BOM_JLC.csv` + `CPL_JLC.csv`. Only U6 (TVP5150AM1, C330404) and
U7 (ADV7391, C662283) have LCSC numbers filled in. Match the rest by the MPN column; they are
all common parts. **Check the rotation preview** on the SOT‑23‑5/6 parts, the TQFP and the QFN
before paying; JLC's footprint zero‑rotation sometimes differs from KiCad's. If the TVP5150 or
ADV7391 is out of stock, buy them elsewhere and hand‑solder them (hot air for the QFN).

**Hand‑solder parts:**
* Raspberry Pi Pico (U13). Solder it flat, or on female headers if you want it removable.
* JST‑XH vertical headers J1–J7.

**Panel / harness parts:**
* Panel RCA jack (composite) and panel 4‑pin mini‑DIN (S‑Video).
* ON‑OFF‑ON toggle switch. Optional: two LEDs (anodes to J7 pins 1/2, cathodes to pin 3;
  330 Ω resistors are on the board).
* JST XH housings: XHP‑9 ×2, XHP‑4, XHP‑3 ×2, XHP‑2 ×2, plus SXH‑001T‑P0.6 crimps.
* Thin coax (RG‑174/179) for the video inputs, and 24 AWG wire.

## Connectors

| Conn | Pins |
|---|---|
| J1 (from IIgs 15‑pin harness) | 1 SYNC · 2 n/c · 3 R · 4 GND · 5 G · 6 GND · 7 B · 8 GND · 9 GND (same numbering as CRT‑board C1) |
| J2 (to CRT board C1) | same as J1 |
| J3 power | 1 = B3 (+9…22 V) · 2 = GND |
| J4 composite | 1 = video · 2 = GND |
| J5 S‑Video | 1 = Y · 2 = GND · 3 = C · 4 = GND (mini‑DIN: Y = pin 3, C = pin 4, GND = pins 1/2) |
| J6 switch | 1 = IIgs (up) · 2 = GND (common) · 3 = Video (down) · centre = Auto |
| J7 LEDs | 1 = IIgs LED + · 2 = Video LED + · 3 = GND |
| JP1 | csync source: 1‑2 (bridged) = XOR gates · 2‑3 = Pico PIO (`CSYNC_MODE = 'pio'`) |

## Install

> **CRT safety.** The anode holds charge long after power‑off. Discharge it before reaching
> near the neck or flyback, and work unplugged. Use an isolation transformer for any live
> measurement. Keep the board and harness well away from the flyback, the anode lead and the
> neck board, and do **not** mount the board on the neck board.

1. **Measure B3** with the monitor on (careful). It's at C4 pin 2 on the CRT board, or the +
   side of C603 (220 µF/25 V). The board wants **9–22 V** at about 100 mA. If you read
   something else, stop: find another 9–22 V secondary rail instead.
2. **Check the sync input.** With the monitor unplugged and the 15‑pin harness off C1,
   measure from C1 pin 1 to ground. Expect kΩ. If it reads around 80 Ω, don't power up:
   the sync driver (74AHCT1G125 + 47 Ω) is sized for a TTL‑style load and would be
   overloaded, so R35 and the driver need rethinking first.
3. **Program the Pico first.** Flash the MicroPython UF2 (hold BOOTSEL, drop the UF2 on the
   drive). Then open `firmware/main.py` in Thonny and *Save as → Raspberry Pi Pico → main.py*.
4. **Bench test (optional, recommended).** Power the board from the Pico's USB alone; it runs
   the whole board.
   * Feed composite or S‑Video in and watch the Thonny shell. You want `tvp88` with bits 1 and 2
     set (H + V lock, e.g. `06`, `0E`, `8E`) and `src VIDEO`.
   * You can view the output on any 15 kHz RGB set: R, G, B straight from J2, with **470 Ω in
     series with the sync** for a SCART‑style 75 Ω sync input.
5. **Harness.** Unplug the 15‑pin harness from C1, cut it at a convenient length, and crimp
   XHP‑9 housings on both halves keeping the pin order:
   * the half going to the rear 15‑pin connector → **J1**
   * the half with the original C1 plug → **J2** (plug that back into C1)

   You never need to identify the C1 connector type this way. Keep the R/G/B wires paired
   with their ground wires.
6. **Power.** Run J3 pin 1 to B3 and pin 2 to CRT‑board ground (the − side of C603, or a C1
   ground pin). The 0.5 A fuse, reverse diode and 24 V TVS are on the board.
7. **Rear panel.** Mount the RCA, mini‑DIN, switch and LEDs. Use coax for J4/J5, with the
   shields to the GND pins. Mount the board on M3 nylon standoffs, away from the HV parts.
8. **First power‑up.** Put the switch up (IIgs) and confirm the IIgs looks exactly as before.
   Then try Auto and Video with a console connected.

## Using it

* **Switch up** = IIgs, **down** = Video, **centre** = Auto.
* **Auto:** whichever source came on most recently wins, and it falls back to the other when
  a source goes away. Set `AUTO_POLICY = 'iigs'` if you'd rather have the IIgs always win.
* **Inputs:** S‑Video wins if both inputs are connected. The firmware re‑scans only when the
  current input loses lock.
* **LEDs:** steady means that source is selected and has signal. Blinking means it's selected
  but has no signal.
* **Sync polarity:** the decoded csync automatically copies the IIgs sync polarity whenever
  the IIgs is on (negative by default). Set `CSYNC_NEGATIVE` to force it.

## Tuning (`firmware/main.py`)

* **`HSYNC_START`**: shifts the decoded picture horizontally against the sync, in steps of
  4 pixel clocks.
  * If the console picture sits off‑centre compared with the IIgs, change it by ±1–2.
  * Ctrl‑C in Thonny, then call `tvp_w(0x16, 0x8C)` to try a value live.
  * Then fix the constant in the file.
* **`CSYNC_MODE = 'pio'`**: cut JP1 1‑2 and bridge 2‑3. The Pico then generates an AND‑type
  csync (no serrations) instead of the XOR one. Try this if the top of the picture bends
  with XOR sync.
* **`USE_WATCHDOG = True`**: turn on once everything is tuned.
* **Status line:** printed every 2 s on the USB serial. `tvp88` is the decoder status: bit1 H
  lock, bit2 V lock, bit3 colour lock. `iigs edges/50ms` is about 787 when the IIgs is running.

## Design notes

* **Video levels.** The ADV7391 runs its DACs in full‑drive mode (RSET 510 Ω). There's a
  75 Ω shunt at each DAC, and the monitor's own ~78 Ω input termination (10 + 68 Ω) makes up
  the other half of the 37.5 Ω doubly‑terminated load. That gives standard 0.7 V RGB at the
  AN5356.
* **DAC filtering.** Each output gets a 150 pF / 1.5 µH / 150 pF filter (about 15 MHz,
  −70 dB at 209.5 MHz). That meets the ADV7391's 16× oversampling requirement.
* **Video inputs.** Each is terminated 37.4 + 37.4 Ω, which halves the signal into the
  TVP5150's 0.75 Vpp range. Composite and chroma are AC‑coupled *before* the TS5A3159A
  switch, so AC‑coupled console outputs that swing below 0 V can't reach the switch's body
  diodes.
* **Source switch and sync.** The SN74CBT3257 FET switch passes the IIgs signals with ~5 Ω.
  R34 holds it on the IIgs side until the Pico boots, so the IIgs works even with no
  firmware. Sync passes through the switch and is then re‑driven to 5 V by the 74AHCT1G125.
* **Protection.** An SRV05‑4 guards the rear 15‑pin lines. Its VP pin is deliberately left
  open so an IIgs that's on while the monitor is off can't back‑power the board.
* **Register scripts.** These come from the datasheets:
  * TVP5150AM1: 0x03 = 0x0D, 0x0D = 0x07, 0x04 = 0xC0, 0x28 = 0x00, 0x00 = input
  * ADV7391: 0x17 = 0x02, 0x00 = 0x1C, 0x01 = 0x00, 0x80 = 0x10/0x11, 0x82 = 0xC1,
    0x02 &= ~0x30
