import pcbnew, itertools, sys
b = pcbnew.LoadBoard(sys.argv[1])
BW, BH = float(sys.argv[2]), float(sys.argv[3])
def bbox(f):
    cy = f.GetCourtyard(pcbnew.F_CrtYd)
    bb = cy.BBox() if cy.OutlineCount() else f.GetBoundingBox(False, False)
    return (bb.GetX(), bb.GetY(), bb.GetX() + bb.GetWidth(), bb.GetY() + bb.GetHeight())
bx = {f.GetReference(): bbox(f) for f in b.GetFootprints()}
ov = [(a, c, round(pcbnew.ToMM(min(A[2], B[2]) - max(A[0], B[0])), 2), round(pcbnew.ToMM(min(A[3], B[3]) - max(A[1], B[1])), 2))
      for (a, A), (c, B) in itertools.combinations(bx.items(), 2) if min(A[2], B[2]) > max(A[0], B[0]) and min(A[3], B[3]) > max(A[1], B[1])]
print('overlaps', len(ov)); [print(o) for o in ov]
for r, (x1, y1, x2, y2) in bx.items():
    X1, Y1, X2, Y2 = [pcbnew.ToMM(v) - 100 for v in (x1, y1, x2, y2)]
    if (X1 < -0.01 or Y1 < -0.01 or X2 > BW + 0.01 or Y2 > BH + 0.01) and not r.startswith(('J', 'U13')):
        print('outside', r, round(X1, 2), round(Y1, 2), round(X2, 2), round(Y2, 2))
from collections import Counter
cnt = Counter(p.GetNetname() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname())
print('single-pad nets:', [n for n, c in cnt.items() if c < 2])
