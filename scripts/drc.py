import pcbnew, re, sys, collections
p = sys.argv[1]
b = pcbnew.LoadBoard(p)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
rpt = p.replace('.kicad_pcb', '_drc.rpt')
pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
txt = open(rpt).read()
items = re.split(r'\n(?=\[)', txt)
cnt = collections.Counter(re.findall(r'^\[(\w+)\]', txt, re.M))
print(dict(cnt))
skip = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else {'lib_footprint_issues', 'silk_over_copper', 'silk_overlap'}
for it in items:
    m = re.match(r'\[(\w+)\]', it)
    if m and m.group(1) not in skip:
        print(it.strip()[:420]); print('--')
