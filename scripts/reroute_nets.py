"""Rip up the given nets, lock everything else, and let Freerouting route only those nets, with
edge keepouts. Each pcbnew step runs in its own process (pcbnew's SWIG types misbehave after a
board has been saved in the same process).
Usage: reroute_nets.py in.kicad_pcb out.kicad_pcb NET [NET...]"""
import os, sys, re, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, 'route')
BASE, DSN, SES = (os.path.join(R, n) for n in ('reroute_base.kicad_pcb', 'reroute.dsn', 'reroute.ses'))

def step_prep(src, nets):
    import pcbnew
    b = pcbnew.LoadBoard(src)
    for t in list(b.GetTracks()):
        if t.GetNetname() in nets: b.Remove(t)
        else: t.SetLocked(True)
    b.Save(BASE)

def step_dsn():
    import pcbnew
    from edge_keepout import add_edge_keepouts
    b = pcbnew.LoadBoard(BASE)
    add_edge_keepouts(b)
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    pcbnew.ExportSpecctraDSN(b, DSN)

def step_import(dst, nets):
    import pcbnew
    from ses_import import sexp, find
    b = pcbnew.LoadBoard(BASE)
    routes = next(find(sexp(open(SES).read()), 'routes')); res = next(find(routes, 'resolution'))
    scale = 1000.0 / float(res[2])
    lay = {b.GetLayerName(l): l for l in range(pcbnew.PCB_LAYER_ID_COUNT)}
    nt = nv = 0
    for netnode in find(next(find(routes, 'network_out')), 'net'):
        if netnode[1] not in nets: continue                  # only the ripped-up nets
        net = b.FindNet(netnode[1])
        for w in find(netnode, 'wire'):
            for p in find(w, 'path'):
                xy = [float(v) for v in p[3:] if not isinstance(v, list)]
                pts = [(int(xy[i] * scale), int(-xy[i + 1] * scale)) for i in range(0, len(xy), 2)]
                for a, c in zip(pts, pts[1:]):
                    if a == c: continue
                    t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(*a)); t.SetEnd(pcbnew.VECTOR2I(*c))
                    t.SetWidth(int(float(p[2]) * scale)); t.SetLayer(lay[p[1]]); t.SetNet(net); b.Add(t); nt += 1
        for v in find(netnode, 'via'):
            m = re.search(r'_(\d+):(\d+)_um', v[1])
            via = pcbnew.PCB_VIA(b); via.SetPosition(pcbnew.VECTOR2I(int(float(v[2]) * scale), int(-float(v[3]) * scale)))
            via.SetWidth(int(m.group(1)) * 1000); via.SetDrill(int(m.group(2)) * 1000); via.SetNet(net)
            via.SetViaType(pcbnew.VIATYPE_THROUGH); via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); b.Add(via); nv += 1
    for t in b.GetTracks():
        t.SetLocked(False)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    print('re-routed', sorted(nets), 'tracks/vias', (nt, nv), 'unrouted', b.GetConnectivity().GetUnconnectedCount(True))
    b.Save(dst)

if __name__ == '__main__':
    if sys.argv[1] == '--step':
        what = sys.argv[2]
        if what == 'prep': step_prep(sys.argv[3], set(sys.argv[4:]))
        elif what == 'dsn': step_dsn()
        elif what == 'import': step_import(sys.argv[3], set(sys.argv[4:]))
        sys.exit(0)
    src, dst, nets = sys.argv[1], sys.argv[2], sys.argv[3:]
    me = [sys.executable, os.path.abspath(__file__), '--step']
    subprocess.run(me + ['prep', src] + nets, check=True)
    subprocess.run(me + ['dsn'], check=True)
    jar = os.environ.get('FR_JAR', '/home/claude/tools/freerouting.jar')
    subprocess.run('cd %s && rm -f reroute.ses && timeout 900 xvfb-run -a java -jar %s -de reroute.dsn -do reroute.ses '
                   '-mp 20 -mt 1 > reroute.log 2>&1' % (R, jar), shell=True)
    subprocess.run(me + ['import', dst] + nets, check=True)
