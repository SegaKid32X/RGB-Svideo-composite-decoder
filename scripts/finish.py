"""Pours, stitching vias, silkscreen clean-up on the routed board."""
import math, sys, pcbnew
src, dst = sys.argv[1], sys.argv[2]
b = pcbnew.LoadBoard(src)
b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
TOMM, FROMMM = pcbnew.ToMM, pcbnew.FromMM
O, BW, BH = 100.0, 108.0, 69.0
gnd = b.FindNet('GND')

# --- GND pours on the other three copper layers ---------------------------------------------
for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(gnd)
    o = z.Outline(); o.NewOutline()
    for (x, y) in ((0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)):
        o.Append(FROMMM(O + x), FROMMM(O + y))
    z.SetLocalClearance(FROMMM(0.25)); z.SetMinThickness(FROMMM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(FROMMM(0.25)); z.SetThermalReliefSpokeWidth(FROMMM(0.35))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    b.Add(z)

# --- stitching vias on a 3.5 mm grid wherever nothing else is near --------------------------
obst = []   # (kind, data, netname)
for f in b.GetFootprints():
    cy = f.GetCourtyard(pcbnew.F_CrtYd)
    if cy.OutlineCount():
        bb = cy.BBox(); obst.append(('rect', (TOMM(bb.GetX()) - O, TOMM(bb.GetY()) - O, TOMM(bb.GetRight()) - O, TOMM(bb.GetBottom()) - O), None))
    for p in f.Pads():
        bb = p.GetBoundingBox(); obst.append(('rect', (TOMM(bb.GetX()) - O, TOMM(bb.GetY()) - O, TOMM(bb.GetRight()) - O, TOMM(bb.GetBottom()) - O), p.GetNetname()))
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        q = t.GetPosition(); obst.append(('circ', (TOMM(q.x) - O, TOMM(q.y) - O, TOMM(t.GetWidth()) / 2), t.GetNetname()))
    else:
        s, e = t.GetStart(), t.GetEnd()
        obst.append(('seg', (TOMM(s.x) - O, TOMM(s.y) - O, TOMM(e.x) - O, TOMM(e.y) - O, TOMM(t.GetWidth()) / 2), t.GetNetname()))
def dist(kind, d, x, y):
    if kind == 'rect': return math.hypot(max(d[0] - x, 0, x - d[2]), max(d[1] - y, 0, y - d[3]))
    if kind == 'circ': return math.hypot(d[0] - x, d[1] - y) - d[2]
    ax, ay, bx, by, hw = d; vx, vy = bx - ax, by - ay; L = vx * vx + vy * vy
    t = 0 if L == 0 else max(0, min(1, ((x - ax) * vx + (y - ay) * vy) / L))
    return math.hypot(ax + t * vx - x, ay + t * vy - y) - hw
n = 0
y = 2.0
while y < BH - 1.5:
    x = 2.0
    while x < BW - 1.5:
        ok = True
        for kind, d, net in obst:
            lim = 0.25 + 0.3 if kind != 'rect' or net is not None else 0.3   # courtyards: keep out entirely
            if dist(kind, d, x, y) < lim: ok = False; break
        if ok:
            v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(FROMMM(O + x), FROMMM(O + y)))
            v.SetWidth(FROMMM(0.6)); v.SetDrill(FROMMM(0.3)); v.SetNet(gnd)
            v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); b.Add(v)
            obst.append(('circ', (x, y, 0.3), 'GND')); n += 1
        x += 3.5
    y += 3.5
print('stitching vias', n)

# --- silkscreen: board labels first, then park the kept reference designators where they fit ---
def silk(txt, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(b); t.SetText(txt); t.SetPosition(pcbnew.VECTOR2I(FROMMM(O + x), FROMMM(O + y)))
    t.SetLayer(layer); t.SetTextSize(pcbnew.VECTOR2I(FROMMM(size), FROMMM(size))); t.SetTextThickness(FROMMM(size * 0.15))
    t.SetTextAngleDegrees(rot); b.Add(t); return t
labels = [silk('B3 IN', 11.2, 9.2, 0.9), silk('+  -', 11.2, 1.4, 0.9),
          silk('FROM 15-PIN (IIgs)', 67.0, 1.2, 0.9), silk('S1 R3 G5 B7', 75.5, 9.6, 0.8),
          silk('TO CRT BOARD C1', 93.0, 1.2, 0.9), silk('S1 R3 G5 B7', 101.5, 9.6, 0.8),
          silk('CVBS', 8.6, 21.0, 0.9), silk('S-VIDEO', 4.0, 44.4, 0.9),
          silk('Y', 7.0, 33.0, 0.8), silk('G', 7.0, 35.5, 0.8), silk('C', 7.0, 38.0, 0.8), silk('G', 7.0, 40.5, 0.8),
          silk('IIgs', 12.0, 60.7, 0.8), silk('GND', 14.5, 60.7, 0.8), silk('VID', 17.0, 60.7, 0.8), silk('SWITCH', 14.5, 68.25, 0.8),
          silk('IIGS', 24.0, 60.85, 0.8), silk('VID', 26.6, 60.85, 0.8), silk('GND', 29.0, 60.85, 0.8), silk('LEDS', 26.5, 68.25, 0.8),
          silk('JP1 CSYNC: 1-2 XOR / 2-3 PICO', 44.0, 27.0, 0.8)]

def box(item):
    bb = item.GetBoundingBox()
    return (TOMM(bb.GetX()) - O, TOMM(bb.GetY()) - O, TOMM(bb.GetRight()) - O, TOMM(bb.GetBottom()) - O)
def hit(a, c, m=0.0):
    return not (a[2] + m <= c[0] or c[2] + m <= a[0] or a[3] + m <= c[1] or c[3] + m <= a[1])

obst = []
for f in b.GetFootprints():
    for p in f.Pads():
        obst.append(box(p))
    for g in f.GraphicalItems():
        if g.GetLayer() == pcbnew.F_SilkS and not isinstance(g, pcbnew.PCB_TEXT): obst.append(box(g))
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA): obst.append(box(t))
for t in labels: obst.append(box(t))

KEEP = lambda r: (r.startswith(('U', 'J', 'Y', 'D', 'TP')) or r in ('L1', 'F1')) and r != 'JP1'
moved = hidden = 0
for f in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    r = f.Reference(); ref = f.GetReference(); f.Value().SetVisible(False)
    if not KEEP(ref):
        r.SetVisible(False); continue
    r.SetTextSize(pcbnew.VECTOR2I(FROMMM(0.9), FROMMM(0.9))); r.SetTextThickness(FROMMM(0.14))
    r.SetTextAngleDegrees(0)
    cb = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
    x1, y1, x2, y2 = TOMM(cb.GetX()) - O, TOMM(cb.GetY()) - O, TOMM(cb.GetRight()) - O, TOMM(cb.GetBottom()) - O
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    w = 0.65 * len(ref) + 0.2
    MANUAL = {'U10': (42.6, 21.5), 'U9': (30.6, 22.5)}
    if ref in MANUAL:
        r.SetPosition(pcbnew.VECTOR2I(FROMMM(O + MANUAL[ref][0]), FROMMM(O + MANUAL[ref][1])))
        obst.append(box(r)); moved += 1; continue
    cands = [(cx, cy)] if ref in ('U6', 'U8', 'U13') else []
    cands += [(cx, y1 - 0.65), (cx, y2 + 0.65), (x1 - w / 2 - 0.3, cy), (x2 + w / 2 + 0.3, cy),
              (x1 - w / 2 - 0.3, y1 - 0.5), (x2 + w / 2 + 0.3, y1 - 0.5), (x1 - w / 2 - 0.3, y2 + 0.5), (x2 + w / 2 + 0.3, y2 + 0.5)]
    for k in range(1, 8):
        cands += [(cx, y1 - 0.65 - k), (cx, y2 + 0.65 + k), (x1 - w / 2 - 0.3 - k, cy), (x2 + w / 2 + 0.3 + k, cy)]
    placed = False
    for (x, y) in cands:
        r.SetPosition(pcbnew.VECTOR2I(FROMMM(O + x), FROMMM(O + y)))
        tb = box(r)
        if tb[0] < 0.3 or tb[1] < 0.3 or tb[2] > BW - 0.3 or tb[3] > BH - 0.3: continue
        if any(hit(tb, o, 0.12) for o in obst): continue
        obst.append(tb); placed = True; moved += 1; break
    if not placed:
        r.SetVisible(False); hidden += 1; print('no room for ref', ref)
print('refs placed', moved, 'hidden', hidden)
b.Save(dst)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(dst)
