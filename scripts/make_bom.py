import csv, json, sys, collections, pcbnew
board, parts_json, outdir = sys.argv[1:4]
b = pcbnew.LoadBoard(board)
info = {p['ref']: p for p in json.load(open(parts_json))}
DESC = {
 'TVP5150AM1': 'Video decoder NTSC/PAL, BT.656 out (TI)', 'ADV7391': 'SD/HD video encoder, 10-bit DACs (ADI)',
 'SN74CBT3257': '4-bit 2:1 FET mux (source switch)', '74AHCT1G125': 'Buffer, TTL inputs, 5 V out (csync driver)',
 '74LVC1G86': 'XOR gate', '74LVC1G17': 'Schmitt buffer (IIgs sync detect)', 'TS5A3159A': 'SPDT analog switch (CVBS / chroma)',
 'SRV05-4': 'ESD array (rear 15-pin lines)', 'AP63205WU': '5 V 2 A buck, 3.8-32 V in', 'Raspberry Pi Pico': 'RP2040 module (controller)',
}
SMT_EXCLUDE = ('U13', 'J', 'TP', 'H', 'JP')
rows = []
for f in b.GetFootprints():
    ref = f.GetReference(); p = info.get(ref, {})
    if not p.get('bom', True): continue
    pos = f.GetPosition()
    rows.append(dict(ref=ref, value=f.GetValue(), fp=f.GetFPIDAsString().split(':')[-1], mpn=p.get('mpn', ''), lcsc=p.get('lcsc', ''),
                     note=p.get('note', ''), x=pcbnew.ToMM(pos.x), y=-pcbnew.ToMM(pos.y), rot=f.GetOrientationDegrees() % 360,
                     smt=not ref.startswith(SMT_EXCLUDE)))
def key(r): return (r['value'], r['fp'], r['mpn'])
groups = collections.OrderedDict()
for r in sorted(rows, key=lambda r: (r['ref'][0], int(''.join(c for c in r['ref'] if c.isdigit()) or 0))):
    groups.setdefault(key(r), []).append(r)
with open(f'{outdir}/BOM_full.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Qty', 'Designators', 'Value', 'Footprint', 'MPN', 'LCSC', 'Description / note', 'Assembly'])
    for (val, fp, mpn), rs in groups.items():
        notes = '; '.join(sorted({r['note'] for r in rs if r['note']}))
        desc = next((d for k, d in DESC.items() if val.startswith(k)), '')
        w.writerow([len(rs), ' '.join(r['ref'] for r in rs), val, fp, mpn, rs[0]['lcsc'], '; '.join(x for x in (desc, notes) if x),
                    'SMT' if rs[0]['smt'] else 'hand-solder'])
with open(f'{outdir}/BOM_JLC.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'Manufacturer Part #'])
    for (val, fp, mpn), rs in groups.items():
        if not rs[0]['smt']: continue
        w.writerow([val, ','.join(r['ref'] for r in rs), fp, rs[0]['lcsc'], mpn])
with open(f'{outdir}/CPL_JLC.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in rows:
        if r['smt']: w.writerow([r['ref'], f"{r['x']:.3f}mm", f"{r['y']:.3f}mm", 'Top', f"{r['rot']:.0f}"])
print('BOM lines', len(groups), 'SMT parts', sum(r['smt'] for r in rows), 'hand parts', sum(not r['smt'] for r in rows))
