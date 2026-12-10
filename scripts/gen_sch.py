#!/usr/bin/env python3
"""Generate a KiCad 7 schematic (net-label style) whose connectivity is read straight from
the routed PCB, and link every PCB footprint to its schematic symbol."""
import json, math, sys, uuid as _uuid, pcbnew

PCB, PARTS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PROJECT = 'scart_decoder'
b = pcbnew.LoadBoard(PCB)
parts = {p['ref']: p for p in json.load(open(PARTS))}
U = lambda: str(_uuid.uuid4())
ROOT = U()
G = 2.54

PIN_NAMES = {
 'TVP5150AM1': 'AIP1A AIP1B PLL_AGND PLL_AVDD XTAL1 XTAL2 AGND RESETB SCLK IO_DVDD YOUT7/I2CSEL YOUT6 YOUT5 YOUT4 '
               'YOUT3 YOUT2 YOUT1 YOUT0 DGND DVDD SCL SDA FID/GLCO VSYNC/PALI HSYNC AVID INTREQ/GPCL/VBLK PDN REFP REFM '
               'CH_AGND CH_AVDD',
 'ADV7391': 'VDD_IO P2 P3 P4 VDD DGND P5 P6 P7 ALSB SDA SCL CLKIN ~{RESET} PGND EXT_LF PVDD AGND VAA DAC3(R) DAC2(B) '
            'DAC1(G) COMP RSET SFL VSYNC HSYNC VDD DGND P0 P1 GND_IO EPAD',
 'SN74CBT3257': 'S 1B1 1B2 1A 2B1 2B2 2A GND 3A 3B2 3B1 4A 4B2 4B1 ~{OE} VCC',
 'AP63205WU': 'FB EN VIN GND SW BST', 'TLV755': 'IN GND EN NC OUT', 'TS5A3159A': 'NO GND NC COM V+ IN',
 '74LVC1G86': 'A B GND Y VCC', '74AHCT1G125': '~{OE} A GND Y VCC', '74LVC1G17': 'NC A GND Y VCC',
 'XTAL': 'X1 GND X2 GND',
 'PICO': 'GP0 GP1 GND GP2 GP3 GP4 GP5 GND GP6 GP7 GP8 GP9 GND GP10 GP11 GP12 GP13 GND GP14 GP15 GP16 GP17 GND GP18 '
         'GP19 GP20 GP21 GND GP22 RUN GP26 GP27 AGND GP28 ADC_VREF 3V3_OUT 3V3_EN GND VSYS VBUS',
}
NAMED = {  # footprint keyword -> ordered (pad, pin name)
 'SCART': [(str(n), nm) for n, nm in zip(range(1, 22), ['AUD_R_OUT', 'AUD_R_IN', 'AUD_L_OUT', 'AUD_GND', 'B_GND', 'AUD_L_IN',
            'B', 'STATUS', 'G_GND', 'DATA2', 'G', 'DATA1', 'R_GND', 'DATA_GND', 'R', 'BLANKING', 'VIDEO_GND',
            'BLANK_GND', 'VIDEO_OUT', 'VIDEO_IN', 'SHIELD'])] + [('MP', 'PEGS')],
 'USB_C': [('A9', 'VBUS'), ('B9', 'VBUS'), ('A5', 'CC1'), ('B5', 'CC2'), ('A12', 'GND'), ('B12', 'GND'), ('S1', 'SHIELD')],
 'MiniDIN': [('1', 'GND_Y'), ('2', 'GND_C'), ('3', 'Y'), ('4', 'C'), ('SH', 'SHIELD')],
 'RCA': [('2', 'CENTRE'), ('1', 'SLEEVE')],
}
def kind_of(ref, val):
    for k in PIN_NAMES:
        if val.startswith(k): return k
    if val.startswith('TLV7553') or val.startswith('TLV7551'): return 'TLV755'
    if ref.startswith('Y'): return 'XTAL'
    if ref == 'U13': return 'PICO'
    return None

# ---------------------------------------------------------------- collect parts ---
items = []
for f in b.GetFootprints():
    ref = f.GetReference()
    if ref.startswith('H'): continue
    pads = {}
    for p in f.Pads():
        if not p.GetNumber() or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH: continue
        if p.GetNumber() in pads and pads[p.GetNumber()]: continue
        pads[p.GetNumber()] = p.GetNetname()
    items.append(dict(ref=ref, val=f.GetValue(), fp=parts[ref]['fp'], pads=pads, mpn=parts[ref].get('mpn', ''),
                      lcsc=parts[ref].get('lcsc', ''), fpobj=f))

def sort_key(n): return int(n) if n.isdigit() else 999

# ---------------------------------------------------------------- symbol library --
lib, libdone = [], set()
def fnt(sz=1.27, hide=False, extra=''):
    return f'(effects (font (size {sz} {sz})){extra}{" hide" if hide else ""})'

def ic_symbol(name, pinlist):
    """Box symbol: first half of the pins down the left side, rest up the right side (like a DIP)."""
    n = len(pinlist); left = pinlist[:math.ceil(n / 2)]; right = list(reversed(pinlist[math.ceil(n / 2):]))
    rows = max(len(left), len(right))
    lw = max([len(p[1]) for p in left] + [1]); rw = max([len(p[1]) for p in right] + [1])
    half_w = max(7.62, round((lw + rw) * 0.75 / G + 1) * G / 2 + G)
    half_w = math.ceil(half_w / G) * G
    top = (rows - 1) * G / 2; top = math.ceil(top / G) * G
    pins, geo = [], {}
    for i, (num, pname) in enumerate(left):
        y = top - i * G; pins.append((num, pname, -half_w - G * 2, y, 0)); geo[num] = (-half_w - G * 2, y, 'L')
    for i, (num, pname) in enumerate(right):
        y = top - i * G; pins.append((num, pname, half_w + G * 2, y, 180)); geo[num] = (half_w + G * 2, y, 'R')
    body = (-half_w, top + G, half_w, top - rows * G)
    return pins, geo, body

def two_pin_symbol():
    pins = [('1', '~', 0, 3.81, 270), ('2', '~', 0, -3.81, 90)]
    return pins, {'1': (0, 3.81, 'T'), '2': (0, -3.81, 'B')}, (-1.016, 2.54, 1.016, -2.54)

def conn_symbol(n):
    pins, geo = [], {}
    top = math.ceil((n - 1) * G / 2 / G) * G
    for i in range(n):
        y = top - i * G; pins.append((str(i + 1), f'Pin_{i+1}', -5.08, y, 0)); geo[str(i + 1)] = (-5.08, y, 'L')
    return pins, geo, (-2.54, top + 1.27, 1.27, top - (n - 1) * G - 1.27)

def add_lib(sym, pins, body, ref_prefix, pin_names_visible=True, two=False):
    if sym in libdone: return
    libdone.add(sym)
    s = [f'    (symbol "{PROJECT}:{sym}" (in_bom yes) (on_board yes)'
         + ('' if pin_names_visible else ' (pin_names (offset 0) hide)')]
    s.append(f'      (property "Reference" "{ref_prefix}" (at 0 0 0) {fnt()})')
    s.append(f'      (property "Value" "{sym}" (at 0 0 0) {fnt()})')
    s.append(f'      (property "Footprint" "" (at 0 0 0) {fnt(hide=True)})')
    s.append(f'      (property "Datasheet" "" (at 0 0 0) {fnt(hide=True)})')
    x1, y1, x2, y2 = body
    s.append(f'      (symbol "{sym}_0_1"')
    if two:
        s.append(f'        (rectangle (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.254) (type default)) (fill (type none)))')
    else:
        s.append(f'        (rectangle (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.254) (type default)) (fill (type background)))')
    s.append('      )')
    s.append(f'      (symbol "{sym}_1_1"')
    for (num, pname, x, y, ang) in pins:
        ln = 1.27 if two else (2.54 if sym.startswith('CONN') else 5.08)
        s.append(f'        (pin passive line (at {x} {y} {ang}) (length {ln}) (name "{pname}" {fnt()}) (number "{num}" {fnt()}))')
    s.append('      )')
    s.append('    )')
    lib.append('\n'.join(s))

# ---------------------------------------------------------------- placement --------
BLOCKS = [  # name, origin, width, members
    ('POWER  (USB-C 5 V -> LDOs)', (20, 22), 280, lambda r: r in
        'J6 R40 R41 F1 D1 C1 C2 D3 C6 U2 C7 C8 U3 C9 C10 U4 C11 C12 FB1 C13 FB2 C14 TP1 TP2 TP3 TP5'.split()),
    ('SCART OUTPUT, SYNC, BLANKING, AUDIO', (315, 22), 260, lambda r: r in
        'J8 U9 C43 U10 C44 R33 R50 R51 JP2 R52 JP3 JP4 JP5 J4 J5 TP4'.split()),
    ('VIDEO INPUTS', (20, 150), 120, lambda r: r in 'J1 J2 J3 R1 R2 R3 R4 R5 R6 C17 C48 U5 C15 R7 C16'.split()),
    ('DECODER  TVP5150AM1', (150, 150), 155, lambda r: r in
        'U6 Y1 C18 C19 R8 C20 C21 C22 C23 C24 C25 C26 R9 R10 R11 R12 R21'.split()),
    ('ENCODER  ADV7391 + DAC FILTERS', (315, 150), 260, lambda r: r in
        ('U7 C27 C28 C29 C30 C31 C32 C33 C34 C35 C36 R22 R23 R24 R25 R26 R27 R28 R29 R30 R31 R32 '
         'C37 C38 C39 C40 C41 C42 L2 L3 L4').split()),
    ('CONTROLLER + FRONT PANEL  Raspberry Pi Pico (or pin-compatible clone)', (20, 290), 280, lambda r: r in
        'U13 SW1 SW2 SW3 D5 D6 R53 R54 J7 R55 R56 R57 R58 R59 R60 R61 C50 J10'.split()),
]
LABEL_W = lambda s: len(s) * 1.05 + 2.0

placed = []
for (title, (ox, oy), width, pred) in BLOCKS:
    members = [it for it in items if pred(it['ref'])]
    members.sort(key=lambda it: (0 if it['ref'][0] in 'UJ' else 1, it['ref'][0], sort_key(''.join(c for c in it['ref'] if c.isdigit()))))
    x, y, rowh = ox, oy + 12, 0
    for it in members:
        ref, val = it['ref'], it['val']
        k = kind_of(ref, val)
        nk = next((key for key in NAMED if key in it['fp']), None)
        if nk:
            pinlist = [p for p in NAMED[nk] if p[0] in it['pads']]
            sym = {'SCART': 'SCART_Female', 'USB_C': 'USB_C_Power', 'MiniDIN': 'MiniDIN4_SVideo', 'RCA': 'RCA_Jack'}[nk]
            pins, geo, body = ic_symbol(sym, pinlist); add_lib(sym, pins, body, 'J')
            two = False
        elif k:
            pinlist = [(n, nm) for n, nm in zip([str(i + 1) for i in range(len(PIN_NAMES[k].split()))], PIN_NAMES[k].split())]
            pinlist = [p for p in pinlist if p[0] in it['pads']]
            sym = {'TLV755': 'TLV755P', 'XTAL': 'Crystal_4pin', 'PICO': 'RPi_Pico'}.get(k, k)
            pins, geo, body = ic_symbol(sym, pinlist); add_lib(sym, pins, body, 'U' if k != 'XTAL' else 'Y')
            two = False
        elif ref.startswith('J') or ref.startswith('JP'):
            n = len(it['pads']); sym = f'CONN_{n}' if ref.startswith('J') and not ref.startswith('JP') else f'SolderJumper_{n}'
            pins, geo, body = conn_symbol(n); add_lib(sym, pins, body, 'J' if sym.startswith('CONN') else 'JP')
            two = False
        elif ref.startswith('TP'):
            sym = 'TestPoint'; pins = [('1', '~', 0, 3.81, 270)]; geo = {'1': (0, 3.81, 'T')}; body = (-0.762, 2.54, 0.762, 1.016)
            add_lib(sym, pins, body, 'TP', two=True); two = True
        else:
            sym = {'R': 'R', 'C': 'C', 'L': 'L', 'F': 'FB' if ref.startswith('FB') else 'Fuse',
                   'D': 'LED' if 'LED' in it['fp'] else 'D', 'S': 'Switch'}[ref[0]]
            pins, geo, body = two_pin_symbol(); add_lib(sym, pins, body, ref.rstrip('0123456789'), pin_names_visible=False, two=True)
            two = True
        # footprint of the drawing incl. labels
        xs = [g[0] for g in geo.values()]; ys = [g[1] for g in geo.values()]
        lab_l = max([LABEL_W(it['pads'].get(n) or 'NC') for n, g in geo.items() if g[2] == 'L'] + [0])
        lab_r = max([LABEL_W(it['pads'].get(n) or 'NC') for n, g in geo.items() if g[2] in 'RTB'] + [0])
        if two:
            tl = LABEL_W(it['pads'].get('1') or ''); bl = LABEL_W(it['pads'].get('2') or '') if '2' in geo else 0
            w = max(10.16, 7.0 + LABEL_W(it['val']))
            h = 7.62 + tl + bl + 6
        else:
            w = (max(xs) - min(xs)) + lab_l + lab_r + 2 * G + 6
            h = (max(ys) - min(ys)) + 14
        if x + w > ox + width and x > ox:
            x, y, rowh = ox, y + rowh + 6, 0
        if two:
            sx = x + 3.0
            sy = y + tl + 3.81 + 3.0
        else:
            sx = x + lab_l + G + (-min(xs))
            sy = y + max(ys) + 7
        sx, sy = round(sx / 1.27) * 1.27, round(sy / 1.27) * 1.27
        placed.append(dict(it=it, sym=sym, geo=geo, at=(sx, sy), two=two, uuid=U(), block=title))
        x += w; rowh = max(rowh, h)
    placed.append(dict(title=title, at=(ox, oy)))
    print(f'block {title[:22]:22s} x {ox}-{ox+width}  y {oy}-{y + rowh:.0f}')

# ---------------------------------------------------------------- write ---------
o = []
o.append(f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {ROOT})\n  (paper "A2")')
o.append('  (title_block (title "Composite / S-Video to RGB SCART decoder") (date "2026-12-10") '
         '(rev "2.0") (company "SegaKid32X") (comment 1 "Generated from the routed PCB netlist (gen_sch.py)") '
         '(comment 2 "CVBS/Y-C > TVP5150AM1 > BT.656 > ADV7391 RGB > SCART"))')
o.append('  (lib_symbols\n' + '\n'.join(lib) + '\n  )')
body = []
for pl in placed:
    if 'title' in pl:
        x, y = pl['at']
        body.append(f'  (text "{pl["title"]}" (at {x} {y} 0) (effects (font (size 3.5 3.5) (thickness 0.7) bold) (justify left bottom)) (uuid {U()}))')
        continue
    it, (sx, sy) = pl['it'], pl['at']
    ref = it['ref']
    fpname = it['fp']
    props = [('Reference', ref, (sx, sy - (6 if pl['two'] else max(g[1] for g in pl['geo'].values()) + 5)), False),
             ('Value', it['val'], (sx, sy + (6 if pl['two'] else -min(g[1] for g in pl['geo'].values()) + 5)), False),
             ('Footprint', fpname, (sx, sy), True), ('Datasheet', '', (sx, sy), True),
             ('MPN', it['mpn'], (sx, sy), True), ('LCSC', it['lcsc'], (sx, sy), True)]
    if pl['two']:
        props[0] = ('Reference', ref, (sx + 2.54, sy - 1.27), False)
        props[1] = ('Value', it['val'], (sx + 2.54, sy + 1.27), False)
    s = [f'  (symbol (lib_id "{PROJECT}:{pl["sym"]}") (at {sx:.2f} {sy:.2f} 0) (unit 1)',
         f'    (in_bom {"yes" if parts[ref].get("bom", True) else "no"}) (on_board yes) (dnp no)',
         f'    (uuid {pl["uuid"]})']
    for (k, v, (px, py), hide) in props:
        just = ' (justify left)' if pl['two'] and k in ('Reference', 'Value') else ''
        s.append(f'    (property "{k}" "{v}" (at {px:.2f} {py:.2f} 0) {fnt(hide=hide, extra=just)})')
    for num in pl['geo']:
        s.append(f'    (pin "{num}" (uuid {U()}))')
    s.append(f'    (instances (project "{PROJECT}" (path "/{ROOT}" (reference "{ref}") (unit 1))))')
    s.append('  )')
    body.append('\n'.join(s))
    # labels on every pin
    for num, (gx, gy, side) in pl['geo'].items():
        px, py = sx + gx, sy - gy
        net = it['pads'].get(num, '')
        if side == 'L': ex, ey, ang, just = px - G, py, 180, 'right'
        elif side == 'R': ex, ey, ang, just = px + G, py, 0, 'left'
        elif side == 'T': ex, ey, ang, just = px, py - G, 90, 'left'
        else: ex, ey, ang, just = px, py + G, 270, 'right'
        if not net:
            body.append(f'  (no_connect (at {px:.2f} {py:.2f}) (uuid {U()}))')
            continue
        body.append(f'  (wire (pts (xy {px:.2f} {py:.2f}) (xy {ex:.2f} {ey:.2f})) (stroke (width 0) (type default)) (uuid {U()}))')
        body.append(f'  (label "{net}" (at {ex:.2f} {ey:.2f} {ang}) (fields_autoplaced) {fnt(extra=f" (justify {just} bottom)")} (uuid {U()}))')
    # link the PCB footprint to this symbol
    it['fpobj'].SetPath(pcbnew.KIID_PATH(f'/{pl["uuid"]}'))
o.extend(body)
o.append('  (sheet_instances (path "/" (page "1")))\n)')
open(OUT, 'w').write('\n'.join(o) + '\n')
b.Save(PCB)
print('symbols', sum(1 for p in placed if 'it' in p), 'lib symbols', len(lib))
