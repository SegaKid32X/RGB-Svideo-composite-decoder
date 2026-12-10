"""Pre-route the escapes the autorouter tends to fail on, then fan every SMD GND pad out to
the In1.Cu GND plane. All of it is locked so Freerouting treats it as fixed."""
import math, sys, pcbnew
src, dst = sys.argv[1], sys.argv[2]
b = pcbnew.LoadBoard(src)
b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
TOMM, FROMMM = pcbnew.ToMM, pcbnew.FromMM
O, BW, BH = 100.0, 100.0, 80.0
gnd = b.FindNet('GND')

def P(x, y): return pcbnew.VECTOR2I(FROMMM(x + O), FROMMM(y + O))
def padxy(ref, num):
    f = b.FindFootprintByReference(ref)
    p = [p for p in f.Pads() if p.GetNumber() == num and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD][0]
    q = p.GetPosition(); return p, (TOMM(q.x) - O, TOMM(q.y) - O)

rects, holes = [], []
for f in b.GetFootprints():
    for p in f.Pads():
        bb = p.GetBoundingBox()
        r = (TOMM(bb.GetX()) - O, TOMM(bb.GetY()) - O, TOMM(bb.GetRight()) - O, TOMM(bb.GetBottom()) - O, p.GetNetname(), p)
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            holes.append(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, (r[2] - r[0]) / 2))
        else:
            rects.append(r)

def d_pt_rect(x, y, r):
    return math.hypot(max(r[0] - x, 0, x - r[2]), max(r[1] - y, 0, y - r[3]))
def d_seg_rect(ax, ay, bx, by, r):
    n = max(2, int(math.hypot(bx - ax, by - ay) / 0.02))
    return min(d_pt_rect(ax + (bx - ax) * i / n, ay + (by - ay) * i / n, r) for i in range(n + 1))
def d_seg_pt(ax, ay, bx, by, px, py):
    vx, vy = bx - ax, by - ay; L = vx * vx + vy * vy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * vx + (py - ay) * vy) / L))
    return math.hypot(ax + t * vx - px, ay + t * vy - py)

vias = []     # (x, y, r, net)
segs = []     # (ax, ay, bx, by, halfw, net)
CLR = 0.16

def via_ok(x, y, r, net, own=()):
    if x < 0.8 or y < 0.8 or x > BW - 0.8 or y > BH - 0.8: return False
    for q in rects:
        if q[5] in own: continue
        need = r + (0.05 if q[4] == net else CLR + 0.03)
        if d_pt_rect(x, y, q) < need: return False
    for (hx, hy, hr) in holes:
        if math.hypot(hx - x, hy - y) < hr + r + 0.4: return False
    for (vx, vy, vr, vn) in vias:
        if math.hypot(vx - x, vy - y) < (0.55 if vn == net else vr + r + CLR): return False
    for (ax, ay, bx, by, hw, sn) in segs:
        if sn != net and d_seg_pt(ax, ay, bx, by, x, y) < r + hw + CLR: return False
    return True

def trk_ok(ax, ay, bx, by, hw, net, own=()):
    for q in rects:
        if q[4] == net or q[5] in own: continue
        if d_seg_rect(ax, ay, bx, by, q) < hw + CLR: return False
    for (vx, vy, vr, vn) in vias:
        if vn != net and d_seg_pt(ax, ay, bx, by, vx, vy) < vr + hw + CLR: return False
    return True

def add_track(a, c, net, w):
    t = pcbnew.PCB_TRACK(b); t.SetStart(P(*a)); t.SetEnd(P(*c))
    t.SetWidth(FROMMM(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(net); t.SetLocked(True); b.Add(t)
    segs.append((a[0], a[1], c[0], c[1], w / 2, net.GetNetname()))

def add_via(x, y, net, d, dr):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y))
    v.SetWidth(FROMMM(d)); v.SetDrill(FROMMM(dr)); v.SetNet(net)
    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
    b.Add(v); vias.append((x, y, d / 2, net.GetNetname()))

# ---- 1. explicit power escapes (board mm) --------------------------------------------------
DX, DY = 8.0, -8.0      # core offset used by gen_scart.py
ESC = [  # (ref, pad, via xy or None, also-connect (ref,pad) or None, width)  -- rev 1.0 core coords
    ('U7', '5', (38.72, 40.30), ('C28', '1'), 0.2),     # ADV VDD (left side, inside the pixel bus)
    ('U7', '28', (42.10, 36.47), ('C29', '1'), 0.2),    # ADV VDD (top)
    ('U7', '1', None, ('C27', '1'), 0.25),              # ADV VDD_IO straight to its cap
    ('C27', '1', (38.10, 36.05), None, 0.25),           # ...and a feed via above that cap
    ('U6', '10', (25.75, 34.00), None, 0.2),            # TVP IO_DVDD, via under the package
    ('U6', '20', (28.30, 32.20), None, 0.2),            # TVP DVDD, via under the package
]
ESC = [(r, p, (v[0] + DX, v[1] + DY) if v else None, o, w) for (r, p, v, o, w) in ESC]
for ref, num, vxy, other, w in ESC:
    p, (px, py) = padxy(ref, num); net = p.GetNet(); nn = net.GetNetname()
    if vxy:
        ok = via_ok(vxy[0], vxy[1], 0.225, nn, own=(p,)) and trk_ok(px, py, vxy[0], vxy[1], w / 2, nn, own=(p,))
        if not ok: print('WARN escape clearance', ref, num, vxy)
        add_track((px, py), vxy, net, w); add_via(vxy[0], vxy[1], net, 0.45, 0.2)
        start = vxy
    else:
        start = (px, py)
    if other:
        op, (ox, oy) = padxy(*other)
        if not trk_ok(start[0], start[1], ox, oy, w / 2, nn, own=(p, op)): print('WARN link clearance', ref, num, other)
        add_track(start, (ox, oy), net, w)

# ---- 2. QFN perimeter GND pins tie straight into the exposed pad -----------------------------
ties = 0
tied = set()
for f in b.GetFootprints():
    if 'QFN' not in f.GetFPIDAsString(): continue
    eps = [p for p in f.Pads() if p.GetNumber() == '33' and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    ep = max(eps, key=lambda p: p.GetBoundingBox().GetWidth())
    e = ep.GetBoundingBox()
    ex1, ey1, ex2, ey2 = TOMM(e.GetX()) - O + 0.3, TOMM(e.GetY()) - O + 0.3, TOMM(e.GetRight()) - O - 0.3, TOMM(e.GetBottom()) - O - 0.3
    for p in f.Pads():
        if p.GetNetname() != 'GND' or p.GetNumber() == '33' or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD: continue
        q = p.GetPosition(); px, py = TOMM(q.x) - O, TOMM(q.y) - O
        tx, ty = min(max(px, ex1), ex2), min(max(py, ey1), ey2)
        if ey1 <= py <= ey2: ty = py
        elif ex1 <= px <= ex2: tx = px
        else: continue                      # corner pin: no straight path into the EP -> via instead
        add_track((px, py), (tx, ty), gnd, 0.25); ties += 1; tied.add((f.GetReference(), p.GetNumber(), round(px, 3), round(py, 3)))

# ---- 3. every other SMD GND pad gets its own via (QFP pins: under the package first) ---------
done = fails = 0
for f in b.GetFootprints():
    isqfp = 'QFP' in f.GetFPIDAsString()
    fc = f.GetPosition(); fx, fy = TOMM(fc.x) - O, TOMM(fc.y) - O
    for p in f.Pads():
        if p.GetNetname() != 'GND' or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not p.IsOnLayer(pcbnew.F_Cu): continue
        q = p.GetPosition(); px, py = TOMM(q.x) - O, TOMM(q.y) - O
        if 'QFN' in f.GetFPIDAsString() and ((f.GetReference(), p.GetNumber(), round(px, 3), round(py, 3)) in tied or p.GetNumber() == '33'): continue
        bb = p.GetBoundingBox(); hw, hh = TOMM(bb.GetWidth()) / 2, TOMM(bb.GetHeight()) / 2
        best = None
        if isqfp:   # inward along the pin's long axis, small via
            ux, uy = (math.copysign(1, fx - px), 0) if hw > hh else (0, math.copysign(1, fy - py))
            for extra in [i * 0.05 for i in range(0, 30)]:
                d = max(hw, hh) + 0.225 + 0.2 + extra
                x, y = px + ux * d, py + uy * d
                if via_ok(x, y, 0.225, 'GND', own=(p,)) and trk_ok(px, py, x, y, 0.125, 'GND', own=(p,)):
                    best = (x, y, 0.45, 0.2, 0.25); break
        if best is None:
            for k in range(16):
                a = k * math.pi / 8; ux, uy = math.cos(a), math.sin(a)
                edge = min(hw / abs(ux) if abs(ux) > 1e-9 else 1e9, hh / abs(uy) if abs(uy) > 1e-9 else 1e9)
                for extra in [i * 0.1 for i in range(0, 16)]:
                    d = edge + 0.35 + extra
                    x, y = px + ux * d, py + uy * d
                    if via_ok(x, y, 0.3, 'GND', own=(p,)) and trk_ok(px, py, x, y, 0.15, 'GND', own=(p,)):
                        if best is None or d < best[5]: best = (x, y, 0.6, 0.3, 0.3, d)
                        break
        if best:
            add_track((px, py), (best[0], best[1]), gnd, best[4]); add_via(best[0], best[1], gnd, best[2], best[3]); done += 1
        else:
            fails += 1; print('no fanout for', f.GetReference(), p.GetNumber(), round(px, 2), round(py, 2))
print('escapes', len(ESC), 'qfn ties', ties, 'gnd fanouts', done, 'failed', fails)
b.Save(dst)
