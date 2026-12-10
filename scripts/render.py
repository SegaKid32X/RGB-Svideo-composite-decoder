import sys, pcbnew, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, Polygon
pcb = sys.argv[1]; out = sys.argv[2]
layers = sys.argv[3].split(',') if len(sys.argv) > 3 else ['F.Cu','B.Cu','In2.Cu']
b = pcbnew.LoadBoard(pcb)
O = 100.0
fig, ax = plt.subplots(figsize=(14, 11.5), dpi=110)
ax.add_patch(Rectangle((0,0),100,80,fill=False,ec='k',lw=1))
col = {'F.Cu':'#c83232','B.Cu':'#3264c8','In2.Cu':'#c8a000','In1.Cu':'#30a030'}
for t in b.GetTracks():
    ln = b.GetLayerName(t.GetLayer())
    if isinstance(t, pcbnew.PCB_VIA):
        p = t.GetPosition(); ax.add_patch(Circle((pcbnew.ToMM(p.x)-O, pcbnew.ToMM(p.y)-O), pcbnew.ToMM(t.GetWidth())/2, color='#888', zorder=5))
        continue
    if ln not in layers: continue
    s, e = t.GetStart(), t.GetEnd()
    ax.plot([pcbnew.ToMM(s.x)-O, pcbnew.ToMM(e.x)-O], [pcbnew.ToMM(s.y)-O, pcbnew.ToMM(e.y)-O], color=col.get(ln,'k'),
            lw=max(0.4, pcbnew.ToMM(t.GetWidth())*5.5), alpha=0.75, solid_capstyle='round', zorder=3)
for f in b.GetFootprints():
    cy = f.GetCourtyard(pcbnew.F_CrtYd)
    if cy.OutlineCount():
        o = cy.Outline(0)
        pts = [(pcbnew.ToMM(o.CPoint(i).x)-O, pcbnew.ToMM(o.CPoint(i).y)-O) for i in range(o.PointCount())]
        ax.add_patch(Polygon(pts, closed=True, fill=False, ec='#bbb', lw=0.5, zorder=1))
    for p in f.Pads():
        bb = p.GetBoundingBox()
        x, y = pcbnew.ToMM(bb.GetX())-O, pcbnew.ToMM(bb.GetY())-O
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        c = '#d4a017' if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH else ('#e06666' if p.IsOnLayer(pcbnew.F_Cu) else '#6699ee')
        ax.add_patch(Rectangle((x,y),w,h,color=c,alpha=0.85,zorder=4))
    pos = f.GetPosition()
    ax.text(pcbnew.ToMM(pos.x)-O, pcbnew.ToMM(pos.y)-O, f.GetReference(), fontsize=5.5, ha='center', va='center', zorder=6,
            color='k', bbox=dict(boxstyle='round,pad=0.1', fc='white', ec='none', alpha=0.6))
ax.set_xlim(-2,110); ax.set_ylim(82,-2); ax.set_aspect('equal'); ax.grid(True, lw=0.2)
ax.set_xticks(range(0,110,5)); ax.set_yticks(range(0,80,5)); ax.tick_params(labelsize=6)
plt.tight_layout(); plt.savefig(out); print('wrote', out)
