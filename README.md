# Composite / S-Video → RGB SCART decoder (rev 2.1)

A small standalone box that turns **composite or S-Video** into **RGB + composite sync + blanking +
audio on a SCART socket**. Use it to drive RGB monitors, SCART TVs, or SCART adapters such as the
[Commodore 1960 SCART adapter](https://github.com/SegaKid32X/Commodore-1960-Scart).

```
S-Video / composite ─► TVP5150AM1 decoder ─BT.656─► ADV7391 encoder ─RGB─► SCART
                              │ HSYNC/VSYNC ─► XOR gates ─csync─┘
           Raspberry Pi Pico (or a pin-compatible clone) runs both chips over I²C,
           plus MENU / UP / DOWN buttons and an optional OLED for the picture menu
```

**Status:** designed, **not built or tested yet**.
* The netlist was checked pin-for-pin against the schematic (381/381 connected pins).
* DRC is clean. The only remaining warnings are KiCad-library ones from the build machine.
* The firmware runs in a simulator, including the menu and a model of the OLED controller, and
  compiles with MicroPython 1.29's `mpy-cross`.
* Register values come from the TI and ADI datasheets. They haven't been confirmed on hardware.

| Top | Bottom |
|---|---|
| ![top](docs/render_top.png) | ![bottom](docs/render_bottom.png) |

Rev 1.0 was an internal board for the AppleColor RGB monitor (A2M6014), with IIgs passthrough. Rev 2.0
replaced it with this standalone SCART box. Rev 2.1 adds UP/DOWN buttons, an OLED connection and a
keyed front-panel header, so the picture can be adjusted without a computer. Rev 1.0 is still in the
git history (commit `c669538`).

---

## Connections

| Edge | Connector | |
|---|---|---|
| left | **J1** S-Video, 4-pin mini-DIN | 1 GND(Y), 2 GND(C), 3 Y, 4 C |
| left | **J3** VIDEO, yellow RCA | composite in, 75 Ω terminated |
| left | **J4 / J5** AUDIO L / R, white / red RCA | passed straight through to SCART, no amplifier |
| right | **J8** SCART OUT, female socket | wired like a source device (DVD player, VCR) |
| bottom | **J6** USB-C | 5 V power only |
| bottom | **U13** Pico | its USB port also powers the box, so you can set it up from one cable |
| top | **SW1** MENU, **SW2** UP, **SW3** DOWN buttons, **D5/D6** LEDs | |
| top | **J7** PANEL (optional, keyed 2×5 box header) | the same buttons and LEDs, plus 3.3 V and I²C for an OLED (see below) |
| top | **J10** OLED (optional, 4-pin 2.54 mm header) | GND, VCC (3.3 V), SCL, SDA, for an OLED module on a jumper cable |
| top | **J2** S-VIDEO AUX (optional, 4-pin JST-XH) | 1 Y, 2 GND, 3 C, 4 GND, to wire a panel-mount S-Video jack instead of J1 |

### SCART output pins

| Pin | Signal | Level / notes |
|---|---|---|
| 15 / 11 / 7 | Red / Green / Blue | 0.7 Vpp into 75 Ω, 75 Ω back-terminated |
| 5 / 9 / 13 | R / G / B grounds | |
| **19** | composite sync | the standard video-out pin; a normal SCART lead carries it to the TV's pin 20 |
| **20** | composite sync, via **JP2** (bridged) | for straight-wired leads and adapters |
| **16** | blanking / RGB select, via **JP3** (bridged) | ≈1.8 V into 75 Ω (spec 1–3 V), from VSYS through 120 Ω |
| 3 / 1 | audio L / R out | |
| 6 / 2 | audio L / R, via **JP4 / JP5** (open) | bridge these only for straight-wired leads |
| 4, 14, 17, 18, 21, shell | ground | |
| 8 | not connected | there's no 12 V on board, so pick the AV/RGB input on the TV yourself |
| 10, 12 | not connected | |

**Cables.** Use a **fully wired** male–male SCART lead. Many cheap leads leave out pins 15/11/7 and 16,
and those give a black or composite-only picture. A standard lead crosses 19↔20, 1↔2 and 3↔6 and
keeps the RGB pins straight. For that, leave JP2 bridged and JP4/JP5 open, as shipped.

With JP2 bridged and a standard lead, the box's pin 20 also meets the TV's video output. That's
harmless: each side sees the other only through 270 Ω.

**Sync.** Composite sync is negative-going. The firmware sets the polarity automatically. It's XOR
type (HSYNC ⊕ VSYNC), which SCART TVs, PVMs and LM1881-based adapters accept. It comes from a 3.3 V
LVC gate through 270 Ω:
* about **0.7 V into a 75 Ω input** (SCART TVs, PVMs, the 1960 adapter's LM1881, which wants 0.5–2 Vpp)
* about **3.3 V into a high-impedance input**, which clears the threshold of monitors with a TTL sync input

There's no sync on green and no 5 V TTL drive into a low impedance.

### Front panel (J7) and OLED (J10)

J7 is a keyed 2×5 box header for a 10-way ribbon cable. Pin 1 is marked on the board, and the
pinout is also printed on the back.

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| 1 | 3.3 V (for the OLED) | 2 | GND |
| 3 | SDA (OLED) | 4 | SCL (OLED) |
| 5 | MENU button | 6 | UP button |
| 7 | DOWN button | 8 | GND |
| 9 | S-Video LED anode (1 kΩ on board) | 10 | Video LED anode (1 kΩ on board) |

* Wire the panel buttons from pins 5–7 to GND. They're in parallel with SW1–SW3 and have 10 kΩ
  pull-ups on the board.
* Wire the LED cathodes to GND.
* The box header is keyed, so a ribbon plug only goes in one way. If you use loose wires instead,
  check pin 1 before powering up.

**OLED:** any 128×64 or 128×32 I²C module works:
* 0.96" and 0.91" modules are usually SSD1306, the firmware default.
* Most 1.3" modules are SH1106: set `OLED_TYPE = 'sh1106'`.
* For a 0.91" module, set `OLED_HEIGHT = 32`.

Plug it into J10 with a 4-wire jumper cable, or wire it to J7 pins 1–4. **Check your module's pin
order before connecting.** J10 is GND-VCC-SCL-SDA, the most common order, but some modules swap GND
and VCC.

The display is optional; without one, the LEDs show what's happening. It has its own I²C bus
(GP26/GP27) and runs from the Pico's 3.3 V output, so a panel cable or a bad module can't disturb the
video chips.

---

## Power

**USB-C, 5 V.** CC is pulled down with 5.1 kΩ, so any charger or port gives plain 5 V with no
PD negotiation. The input goes through a 0.5 A PTC fuse, a 5 V TVS diode and a Schottky that
OR-joins it with the Pico's USB. From there, two TLV75533 regulators (3.3 V digital and 3.3 V
analog) and a TLV75518 (1.8 V) supply the chips.

Expected draw is around 0.2 A. That's an estimate, not a measurement.

---

## Controller: Pico or a clone

Any board with the **Raspberry Pi Pico's 40-pin layout** works: Pico, Pico W, Pico 2, Pico 2 W, and
the AliExpress clones that copy that pinout (purple USB-C RP2040 boards, YD-RP2040 and the like).
* The firmware uses only `machine.Pin`, `machine.I2C`, `machine.WDT` and `framebuf`, with no
  chip-specific registers. The same `main.py` runs on RP2040 and RP2350.
* Pins used:
  * GP4–GP22 and GP26–GP28
  * 3V3 out (pin 36), which powers the panel side
  * VSYS and GND

  GP23–GP25, GP29 and the on-board LED are left alone, so clones that wire those differently still
  work.

Before you solder a clone in:
1. **Check the pinout** against the official Pico pinout: GP0 on pin 1, GND on pins 3/8/13/18/23/28/33/38,
   VSYS on 39, VBUS on 40. Most "Pico-compatible" boards match. Some RP2040 boards don't, for example
   the RP2040-Zero and Pro-Micro styles, and those won't fit.
2. **Check for the VBUS→VSYS diode.** The real Pico has a Schottky between pin 40 (VBUS) and pin 39
   (VSYS), so its USB and the box's USB-C can be plugged in together. On a meter's diode range, red on
   40 and black on 39 should read about 0.2–0.4 V, and the other way round should read open. If your
   clone reads 0 V both ways, it has no diode. In that case use one USB cable at a time.
3. **Mount it on 2.54 mm headers.** Female strips on the board make it swappable. The USB end
   overhangs the left edge, so slightly longer clones (51–53 mm) fit.

### Firmware setup
1. Hold BOOTSEL and plug the board into a computer, then copy the MicroPython UF2 onto it:
   * the **Raspberry Pi Pico** build for RP2040 boards
   * the **Pico 2** build for RP2350 boards

   Almost every clone boots the standard build. If yours doesn't, use the UF2 its seller links.
2. Open [`firmware/main.py`](firmware/main.py) in Thonny, then choose
   **File → Save as → Raspberry Pi Pico → `main.py`**.
3. It runs on every power-up. Settings are at the top of the file:

| Setting | Default | What it does |
|---|---|---|
| `HSYNC_START` | `0x76` | picture position against the sync (see below) |
| `BRIGHTNESS` | `128` | 0–255 |
| `CONTRAST` | `128` | 0–207; it also shifts the black level, so re-check brightness after changing it |
| `SATURATION` | `128` | 0 (black and white) to 255 (about double) |
| `HUE` | `0` | −128 to 127 (−180° to +180°); works on NTSC and PAL, not SECAM |
| `SHARPNESS` | `0` | peaking: 0 off, 1, 2, 3 (strongest) |
| `PREFER` | `'svideo'` | which input Auto picks when both have a signal |
| `EXTRA_STANDARDS` | `True` | also auto-detect PAL-M, PAL-N and NTSC 4.43; set `False` if an NTSC source ever comes out black-and-white |
| `OLED_TYPE` | `'ssd1306'` | `'sh1106'` for most 1.3" modules |
| `OLED_HEIGHT` | `64` | `32` for 0.91" modules |
| `OLED_FLIP` | `False` | turns the display upside down |
| `OLED_TIMEOUT` | `10` | seconds the status screen stays on after a change, then it switches off so it doesn't burn in; `0` keeps it on |
| `DEBUG` | `True` | prints a status line every 2 s in the Thonny shell |
| `USE_WATCHDOG` | `False` | reboots the board if the loop hangs; turn it on once everything works |

### Using it
* **Auto** (power-up default): picks S-Video if it has a signal, otherwise composite. It re-scans when
  the signal drops. NTSC, PAL and SECAM are detected automatically, and the encoder follows.
* **MENU short press:** switch to the other input and stay there (manual).
* **MENU hold 1.5 s:** back to Auto. Both LEDs flash twice.
* **MENU hold 5 s:** picture-position mode, for boards built without UP/DOWN (see below).
* **UP or DOWN:** opens the picture menu (next section).
* **LEDs:** solid means that input is selected and locked. Blinking means it's selected but has no
  signal. Alternating means a menu is open.
* **OLED:** shows the input, Auto/Manual and the detected standard for `OLED_TIMEOUT` seconds after
  anything changes, then switches off. Any button wakes it.

### Picture menu
The picture controls are decoder (TVP5150) registers, so they act on both inputs.

1. Press **UP** or **DOWN** to open the menu at the last item you used. It starts at Saturation.
2. **UP / DOWN** change the value. Hold to repeat; after 2 s it moves in bigger steps.
3. **MENU** goes to the next item:

   | # | Item | Range |
   |---|---|---|
   | 1 | Saturation | 0 (black and white) to 255 (about double), default 128 |
   | 2 | Hue | ±180°, default 0; no effect on SECAM |
   | 3 | Brightness | 0–255, default 128 |
   | 4 | Contrast | 0–207, default 128; it also moves the black level, so recheck brightness |
   | 5 | Sharpness | off, low, medium, high |
   | 6 | Position | picture position against the sync (next section) |

4. **UP + DOWN together** puts the current item back to its default.
5. **Hold MENU 1.5 s**, or leave it alone for 10 s, to close. Changes are saved to `picture.json` on
   the Pico and used at every power-up.

With an OLED, the menu shows the item, its value, the default and a bar, and confirms with "Saved".
Without one:
* the LEDs alternate while the menu is open
* each MENU press blinks the S-Video LED once per item number
* both LEDs flash three times when it saves

You watch the picture itself to judge the value.

### Picture controls from a computer
The values at the top of `main.py` are the power-up defaults. To adjust from the Thonny shell, press
Ctrl-C. The loop stops but the video keeps running. Then:

| Command | Does |
|---|---|
| `pic()` | shows every setting |
| `pic(saturation=150, hue=-6)` | changes any of them live (names as in the table above, plus `hpos`) |
| `save()` | keeps the current settings in `picture.json` on the Pico; they're used at every power-up |
| `defaults()` | deletes `picture.json` and goes back to the values in `main.py` |
| `run()` | restarts the loop (or press reset) |

### Picture position: check this first
The sync is made from the TVP5150's HSYNC, but the ADV7391 delays the RGB by about 84 clocks
(≈3 µs, from ADI's pipeline-delay table). `HSYNC_START = 0x76` delays the sync by 10 steps to match.

TI's datasheet gives the register values but doesn't say in words which way they move the sync. So
check the result on a screen. If the picture is off-centre or one side is cut off:
* **In the menu:** item 6, Position. The value counts sync-delay steps: 0 is TI's default, and the
  default here is +10.
* **With MENU alone:** hold it 5 s, until the LEDs alternate. Each short press moves the picture one
  step one way. Holding moves it the other way and repeats. Leave it alone for 8 s and it saves.
* **From Thonny:** press Ctrl-C, then try `pic(hpos=0x70)`, `pic(hpos=0x7C)` and so on until it's
  right. Run `save()` to keep it.

Both ways save to `picture.json`, together with the other picture settings.

### Troubleshooting
* **`I2C error during init … answering: …`** in the shell tells you which chip isn't responding:
  `0x5C` is the TVP5150, `0x2A` is the ADV7391. Check that chip's soldering and the rails at
  **TP1** VSYS, **TP2** 3V3_D, **TP3** 1V8 (ground is **TP5**).
* **LEDs solid but no picture on the TV:**
  * check that the lead is fully wired
  * check that JP3 (blanking) is bridged
  * select the AV/RGB input by hand (pin 8 isn't driven)
* **Picture rolls or won't hold:** scope **TP4** (CSYNC). Also try opening JP2.
* **Black-and-white picture from an NTSC source:** check that Saturation isn't 0, then set
  `EXTRA_STANDARDS = False`.
* **OLED stays blank:** the shell prints `OLED at 0x3C` at start-up when it finds one.
  * If it doesn't, check the module's pin order and that it's an I²C module (4 pins), not SPI.
  * If it's found but shows garbage or nothing, try `OLED_TYPE = 'sh1106'`, or `OLED_HEIGHT = 32`
    for a 0.91" module.

---

## Ordering and assembly

`fabrication/` has the Gerber zip, `BOM_JLC.csv` and `CPL_JLC.csv` for JLCPCB, plus `BOM_full.csv`.
* **Board:** 4 layers, 100 × 80 mm, 1.6 mm, parts on the top side only.
* **Ground:** In1 is a solid ground plane, and the other layers carry ground pours.
* **Mounting:** four M3 holes.

**Machine-placed parts:** the SMD parts, including the three buttons. LCSC numbers are filled in for the TVP5150AM1 and the
ADV7391. JLC's BOM tool matches the rest by manufacturer part number, so check each match. Also
check stock on both video chips: ADI lists the ADV7391 as *not recommended for new designs*, so buy
them while they're available.

**Hand-soldered:**

| Part | Notes |
|---|---|
| SCART socket J8 | the same right-angle part as on the 1960 adapter |
| 3× RCA, J3–J5 | Same Sky (CUI) RCJ-044, RCJ-043 and RCJ-042 |
| mini-DIN J1 | Same Sky (CUI) MD-40S or equivalent |
| USB-C J6 | GCT USB4125-GF-A |
| Pico U13 | on headers |
| J7 | optional: any 2×5 2.54 mm box header (shrouded), e.g. Connfly DS1013-10S |
| J10, J2 | optional: 4-pin 2.54 mm pin header; 4-pin JST-XH |

### Footprints to check before ordering
* **SCART:** copied from the 1960 adapter, which was checked against three other footprints.
* **RCA:** drawn from the RCJ-04x datasheet dimensions. On the jacks you buy, use a meter to confirm
  that the **centre pin goes to pad 2** and the sleeve to pad 1. Other brands' jacks often differ.
  The board outline already has the notches these jacks need.
* **Mini-DIN:** drawn from the MD-40S datasheet. Pins sit in rows 8.5 and 11.0 mm behind the board
  edge, 6.8 mm apart, with shield tabs at the front. Generic AliExpress S-Video sockets often use
  another layout. If yours doesn't match, skip J1 and wire a panel jack to **J2**.

---

## Repository layout

| Folder | Contents |
|---|---|
| `kicad/` | KiCad 7 project (schematic and PCB are linked) with the custom footprint library in `kicad/lib/` |
| `fabrication/` | Gerbers and drills (zip), BOMs, pick-and-place |
| `docs/` | schematic PDF, renders |
| `firmware/` | `main.py` for MicroPython |
| `scripts/` | the Python generator that produced the board (netlist, placement, autorouting, outputs); see `scripts/README.md` |
