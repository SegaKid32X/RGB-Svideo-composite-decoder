"""Temporary no-track/no-via strips along the board edges, so the autorouter keeps clear of them
(the DSN export turns rule areas into keepouts). Used on a copy before ExportSpecctraDSN only."""
import pcbnew
def add_edge_keepouts(board, bw=100.0, bh=80.0, ox=100.0, oy=100.0, w=0.3):
    ls = pcbnew.LSET()
    for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu): ls.AddLayer(l)
    for (x1, y1, x2, y2) in ((0, 0, bw, w), (0, bh - w, bw, bh), (0, 0, w, bh), (bw - w, 0, bw, bh)):
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowCopperPour(False); z.SetDoNotAllowFootprints(False)
        z.SetLayerSet(ls)
        poly = pcbnew.SHAPE_POLY_SET(); poly.NewOutline()
        for (x, y) in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            poly.Append(pcbnew.FromMM(ox + x), pcbnew.FromMM(oy + y))
        poly.thisown = False                     # the zone takes ownership of the outline
        z.SetOutline(poly)
        board.Add(z)
