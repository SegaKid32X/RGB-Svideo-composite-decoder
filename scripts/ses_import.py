"""Minimal Specctra .ses importer (pcbnew.ImportSpecctraSES needs the GUI's board)."""
import re, sys, pcbnew

def sexp(text):
    tok = re.findall(r'\(|\)|"[^"]*"|[^\s()]+', text)
    st = [[]]
    for t in tok:
        if t == '(':
            st.append([])
        elif t == ')':
            x = st.pop(); st[-1].append(x)
        else:
            st[-1].append(t.strip('"'))
    return st[0][0]

def find(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            yield c

def import_ses(board, path, clear_existing=False):
    root = sexp(open(path).read())
    routes = next(find(root, 'routes'))
    res = next(find(routes, 'resolution'))
    scale = 1000.0 / float(res[2]) if res[1] == 'um' else None   # units -> nm  (um 10 => 100 nm/unit)
    assert scale
    lay = {board.GetLayerName(l): l for l in range(pcbnew.PCB_LAYER_ID_COUNT)}
    if clear_existing:
        for t in list(board.GetTracks()): board.Remove(t)
    nt = nv = 0
    for netnode in find(next(find(routes, 'network_out')), 'net'):
        net = board.FindNet(netnode[1])
        assert net is not None, netnode[1]
        for w in find(netnode, 'wire'):
            for p in find(w, 'path'):
                layer = lay[p[1]]; width = int(float(p[2]) * scale)
                xy = [float(v) for v in p[3:] if not isinstance(v, list)]
                pts = [(int(xy[i] * scale), int(-xy[i + 1] * scale)) for i in range(0, len(xy), 2)]
                for a, b in zip(pts, pts[1:]):
                    if a == b: continue
                    t = pcbnew.PCB_TRACK(board)
                    t.SetStart(pcbnew.VECTOR2I(*a)); t.SetEnd(pcbnew.VECTOR2I(*b))
                    t.SetWidth(width); t.SetLayer(layer); t.SetNet(net)
                    board.Add(t); nt += 1
        for v in find(netnode, 'via'):
            m = re.search(r'_(\d+):(\d+)_um', v[1])
            dia, drill = int(m.group(1)) * 1000, int(m.group(2)) * 1000
            x, y = float(v[2]), float(v[3])
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(pcbnew.VECTOR2I(int(x * scale), int(-y * scale)))
            via.SetWidth(dia); via.SetDrill(drill); via.SetNet(net)
            via.SetViaType(pcbnew.VIATYPE_THROUGH)
            via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            board.Add(via); nv += 1
    return nt, nv

if __name__ == '__main__':
    src, ses, dst = sys.argv[1:4]
    b = pcbnew.LoadBoard(src)
    print('tracks/vias added:', import_ses(b, ses, clear_existing=False))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    print('unrouted connections:', b.GetConnectivity().GetUnconnectedCount(True))
    b.Save(dst)
