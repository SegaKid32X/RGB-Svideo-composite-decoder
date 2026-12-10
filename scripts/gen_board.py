#!/usr/bin/env python3
"""
A2M6014 (AppleColor RGB Monitor) internal composite + S-Video input board.
Generates a2m6014_video.kicad_pcb (+ .kicad_pro) from the netlist below.

Signal path:
  composite / S-Video jacks -> TVP5150AM1 (NTSC/PAL decoder, BT.656 out)
  -> ADV7391 (encoder, SD component RGB out, no sync on RGB)
  -> SN74CBT3257 2:1 switch (IIgs RGB+csync  vs  decoded RGB+csync)
  -> CRT board connector C1 (pin 1 sync, 3 R, 5 G, 7 B, 4/6/8/9 GND)
  csync for decoded video = TVP5150 HSYNC xor VSYNC (polarity set by the Pico),
  regenerated to 5 V TTL by a 74AHCT1G125.
  Raspberry Pi Pico: I2C setup of both chips, IIgs-sync detection, Auto/IIgs/Video switch.
Power: the monitor's B3 rail (C4 pin 2 on the CRT board, 9-24 V) -> AP63205 buck 5 V -> LDOs.
       The Pico's USB also powers the whole board for bench testing.
"""
import os, json, pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
KLIB = '/usr/share/kicad/footprints'
LLIB = os.path.join(HERE, 'lib', 'a2m6014.pretty')
OUT = os.path.join(HERE, 'a2m6014_video.kicad_pcb')
BW, BH = 108.0, 69.0          # board size, mm
OX, OY = 100.0, 100.0         # board origin in KiCad coordinates

def mm(v): return pcbnew.FromMM(v)
def P(x, y): return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))

board = pcbnew.BOARD()
board.SetCopperLayerCount(4)
NETS = {}
def net(name):
    if name is None: return None
    if name not in NETS:
        n = pcbnew.NETINFO_ITEM(board, name); board.Add(n); NETS[name] = n
    return NETS[name]

PARTS = []
def part(ref, fp, value, x, y, rot=0, pins=None, mpn='', lcsc='', note='', bom=True):
    lib, name = fp.split(':')
    path = LLIB if lib == 'a2m6014' else os.path.join(KLIB, lib + '.pretty')
    f = pcbnew.FootprintLoad(path, name)
    assert f is not None, fp
    f.SetFPID(pcbnew.LIB_ID(lib, name)); f.SetReference(ref); f.SetValue(value)
    f.SetPosition(P(x, y)); f.SetOrientationDegrees(rot)
    board.Add(f)
    pins = pins or {}
    for p in f.Pads():
        n = pins.get(p.GetNumber())
        if n: p.SetNet(net(n))
    for k, v in (('MPN', mpn), ('LCSC', lcsc), ('Note', note)):
        if v: f.SetProperty(k, v)
    if not bom:
        f.SetAttributes(f.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    PARTS.append(dict(ref=ref, fp=fp, value=value, mpn=mpn, lcsc=lcsc, note=note, bom=bom))
    return f

# --- passive helpers -------------------------------------------------------------------
R0603 = 'Resistor_SMD:R_0603_1608Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
C1206 = 'Capacitor_SMD:C_1206_3216Metric'
def R(ref, val, a, b, x, y, rot=0, mpn='', note=''):
    return part(ref, R0603, val, x, y, rot, {'1': a, '2': b}, mpn or f'0603 {val} 1%', note=note)
def C(ref, val, a, b, x, y, rot=0, fp=C0603, mpn='', note=''):
    return part(ref, fp, val, x, y, rot, {'1': a, '2': b}, mpn or val, note=note)

CAP100N = 'CL10B104KB8NNNC'   # 100 nF 50 V X7R 0603
CAP1U   = 'CL10A105KB8NNNC'   # 1 uF 25 V X5R 0603
CAP10U  = 'CL21A106KAYNNNE'   # 10 uF 25 V X5R 0805
CAP22U  = 'CL21A226MAQNNNE'   # 22 uF 25 V X5R 0805

# =========================================================================================
# POWER: B3 (9-24 V) -> fuse -> reverse diode -> TVS -> AP63205 5 V -> Schottky -> VSYS
# =========================================================================================
part('J3', 'Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical', 'B3 IN 9-24V', 10, 5, 0,
     {'1': 'VIN_RAW', '2': 'GND'}, 'B2B-XH-A(LF)(SN)', note='From CRT board C4 pin 2 (B3) / C603+')
part('F1', 'Fuse:Fuse_1206_3216Metric', '0.5A', 17.9, 4.5, 0, {'1': 'VIN_RAW', '2': 'VIN_F'}, '0466.500NR')
part('D1', 'Diode_SMD:D_SMA', 'SS34', 24, 4.5, 180, {'1': 'VIN_P', '2': 'VIN_F'}, 'SS34')
part('D2', 'Diode_SMD:D_SMA', 'SMAJ24A', 24, 8.8, 180, {'1': 'VIN_P', '2': 'GND'}, 'SMAJ24A')
C('C1', '10uF 50V', 'VIN_P', 'GND', 29.5, 5.5, 90, C1206, 'CL31A106KBHNNNE')
C('C2', '100nF', 'VIN_P', 'GND', 33.5, 9.2, 0, mpn=CAP100N)
part('U1', 'Package_TO_SOT_SMD:TSOT-23-6', 'AP63205WU', 33.5, 5.5, 0,
     {'1': 'V5_BUCK', '2': 'VIN_P', '3': 'VIN_P', '4': 'GND', '5': 'BUCK_SW', '6': 'BUCK_BST'}, 'AP63205WU-7')
C('C3', '100nF', 'BUCK_BST', 'BUCK_SW', 36.8, 2.6, 0, mpn=CAP100N)
part('L1', 'Inductor_SMD:L_Taiyo-Yuden_NR-40xx', '4.7uH', 40.5, 6.0, 0, {'1': 'BUCK_SW', '2': 'V5_BUCK'}, 'NR4018T4R7M')
C('C4', '22uF', 'V5_BUCK', 'GND', 45, 4.6, 90, C0805, CAP22U)
C('C5', '22uF', 'V5_BUCK', 'GND', 47.3, 4.6, 90, C0805, CAP22U)
part('D3', 'Diode_SMD:D_SOD-123', 'B5819W', 46.5, 9.0, 180, {'1': 'VSYS', '2': 'V5_BUCK'}, 'B5819W')
C('C6', '10uF', 'VSYS', 'GND', 51, 7, 90, C0805, CAP10U)

# LDOs (TLV755P, SOT-23-5: 1 IN, 2 GND, 3 EN, 4 NC, 5 OUT)
part('U2', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75533 (3V3_D)', 28, 14, 0,
     {'1': 'VSYS', '2': 'GND', '3': 'VSYS', '5': '3V3_D'}, 'TLV75533PDBVR')
C('C7', '1uF', 'VSYS', 'GND', 25, 14, 90, mpn=CAP1U)
C('C8', '10uF', '3V3_D', 'GND', 31.5, 14, 90, C0805, CAP10U)
part('U3', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75533 (3V3_A)', 38, 14, 0,
     {'1': 'VSYS', '2': 'GND', '3': 'VSYS', '5': '3V3_A'}, 'TLV75533PDBVR')
C('C9', '1uF', 'VSYS', 'GND', 35, 14, 90, mpn=CAP1U)
C('C10', '10uF', '3V3_A', 'GND', 41.5, 14, 90, C0805, CAP10U)
part('U4', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75518 (1V8)', 48, 14, 0,
     {'1': '3V3_D', '2': 'GND', '3': '3V3_D', '5': '1V8'}, 'TLV75518PDBVR')
C('C11', '1uF', '3V3_D', 'GND', 45, 14, 90, mpn=CAP1U)
C('C12', '10uF', '1V8', 'GND', 51.5, 14, 90, C0805, CAP10U)
part('FB1', 'Inductor_SMD:L_0603_1608Metric', '600R@100MHz', 19.5, 24.8, 90, {'1': '1V8', '2': '1V8_A'}, 'BLM18PG601SN1D')
C('C13', '10uF', '1V8_A', 'GND', 20.5, 21.6, 0, C0805, CAP10U)
part('FB2', 'Inductor_SMD:L_0603_1608Metric', '600R@100MHz', 49.6, 49.6, 0, {'1': '1V8', '2': '1V8_P'}, 'BLM18PG601SN1D')
C('C14', '10uF', '1V8_P', 'GND', 51.0, 47.0, 90, C0805, CAP10U)

# =========================================================================================
# INPUTS: composite (J4) and S-Video (J5). 75 R termination split 37.4+37.4 (halves the
# level for the TVP5150's 0.75 Vpp input range, as on TI's EVM).
# =========================================================================================
part('J4', 'Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical', 'COMPOSITE', 4, 24, 270,
     {'1': 'CVBS_IN', '2': 'GND'}, 'B2B-XH-A(LF)(SN)', note='To rear RCA jack (coax)')
part('J5', 'Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical', 'S-VIDEO', 4, 33, 270,
     {'1': 'Y_IN', '2': 'GND', '3': 'C_IN', '4': 'GND'}, 'B4B-XH-A(LF)(SN)', note='J5 1=Y 2=GND 3=C 4=GND; mini-DIN Y=pin3 C=pin4 GND=pins1,2')
R('R1', '37.4', 'CVBS_IN', 'CVBS_H', 9.5, 24, 0, 'RC0603FR-0737R4L')
R('R2', '37.4', 'CVBS_H', 'GND', 12.0, 26.0, 90, 'RC0603FR-0737R4L')
R('R3', '37.4', 'Y_IN', 'Y_H', 9.5, 33, 0, 'RC0603FR-0737R4L')
R('R4', '37.4', 'Y_H', 'GND', 12.0, 35.0, 90, 'RC0603FR-0737R4L')
R('R5', '37.4', 'C_IN', 'C_H', 9.5, 38, 0, 'RC0603FR-0737R4L')
R('R6', '37.4', 'C_H', 'GND', 12.0, 40.0, 90, 'RC0603FR-0737R4L')
# TS5A3159A (SOT-23-6): 1 NO, 2 GND, 3 NC, 4 COM, 5 V+, 6 IN.  IN low = composite (NC).
part('U5', 'Package_TO_SOT_SMD:SOT-23-6', 'TS5A3159A', 15.0, 29.4, 0,
     {'1': 'C_AC', '2': 'GND', '3': 'CVBS_AC', '4': 'AIP1B', '5': '3V3_D', '6': 'VIN_SEL'}, 'TS5A3159ADBVR')
C('C15', '100nF', '3V3_D', 'GND', 15.0, 26.0, 0, mpn=CAP100N)
R('R7', '10k', 'VIN_SEL', 'GND', 15.0, 33.0, 0, '0603WAF1002T5E')
C('C16', '100nF', 'Y_H', 'AIP1A', 19.0, 27.8, 0, mpn=CAP100N, note='S-Video Y -> AIP1A')
C('C17', '100nF', 'CVBS_H', 'CVBS_AC', 15.0, 23.2, 0, mpn=CAP100N, note='composite coupling (before switch)')
C('C48', '100nF', 'C_H', 'C_AC', 10.5, 30.0, 90, mpn=CAP100N, note='S-Video C coupling (before switch)')

# =========================================================================================
# TVP5150AM1 (U6, TQFP-32 5x5 0.5 mm)
# =========================================================================================
TVP = {'1': 'AIP1A', '2': 'AIP1B', '3': 'GND', '4': '1V8_A', '5': 'XTAL1', '6': 'XTAL2', '7': 'GND',
       '8': 'TVP_RESETB', '9': 'SCLK_T', '10': '3V3_D', '11': 'Y7_T', '12': 'Y6_T', '13': 'Y5_T',
       '14': 'Y4_T', '15': 'Y3_T', '16': 'Y2_T', '17': 'Y1_T', '18': 'Y0_T', '19': 'GND', '20': '1V8',
       '21': 'SCL', '22': 'SDA', '23': None, '24': 'TVP_VS', '25': 'TVP_HS', '26': None,
       '27': 'TVP_INT', '28': 'TVP_PDN', '29': 'REFP', '30': 'REFM', '31': 'GND', '32': '1V8_A'}
part('U6', 'Package_QFP:LQFP-32_5x5mm_P0.5mm', 'TVP5150AM1', 27, 32, 0, TVP, 'TVP5150AM1IPBSR', 'C330404')
part('Y1', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', '14.31818MHz', 19.5, 37.8, 0,
     {'1': 'XTAL1', '2': 'GND', '3': 'XTAL2', '4': 'GND'}, 'ABM8-14.31818MHZ-B2-T', note='CL 18 pF, +/-50 ppm or better')
C('C18', '33pF', 'XTAL1', 'GND', 16.3, 37.8, 90, mpn='0603CG330J500NT')
C('C19', '33pF', 'XTAL2', 'GND', 22.8, 37.8, 90, mpn='0603CG330J500NT')
R('R8', '100k', 'XTAL1', 'XTAL2', 19.5, 41.0, 0, '0603WAF1003T5E')
C('C20', '1uF', 'REFP', 'GND', 26.8, 25.3, 90, mpn=CAP1U)
C('C21', '1uF', 'REFM', 'GND', 25.1, 25.3, 90, mpn=CAP1U)
C('C22', '1uF', 'REFP', 'REFM', 26.0, 22.6, 0, mpn=CAP1U)
C('C23', '100nF', '1V8_A', 'GND', 23.4, 25.3, 90, mpn=CAP100N, note='CH_AVDD pin 32')
C('C24', '100nF', '1V8_A', 'GND', 21.3, 31.5, 180, mpn=CAP100N, note='PLL_AVDD pin 4')
C('C25', '100nF', '1V8', 'GND', 33.0, 31.0, 90, mpn=CAP100N, note='DVDD pin 20')
C('C26', '100nF', '3V3_D', 'GND', 22.0, 43.4, 0, mpn=CAP100N, note='IO_DVDD pin 10')
R('R9', '10k', 'TVP_RESETB', 'GND', 18.3, 34.6, 0, '0603WAF1002T5E')
R('R10', '10k', 'TVP_PDN', '3V3_D', 28.5, 25.3, 90, '0603WAF1002T5E')
R('R11', '10k', 'Y7_T', 'GND', 28.6, 43.6, 90, '0603WAF1002T5E', note='I2CSEL=0 -> TVP5150 at 0xB8')
R('R12', '10k', 'TVP_INT', 'GND', 30.2, 25.3, 90, '0603WAF1002T5E')
# BT.656 bus runs direct (~15 mm); only the 27 MHz clock gets a 33 R source resistor
R('R21', '33', 'SCLK_T', 'CLK27', 24.4, 38.6, 270, '0603WAF330JT5E')

# =========================================================================================
# ADV7391 (U7, LFCSP-32 5x5): SD component RGB out, full-drive DACs (RSET 510 R, 37.5 R load)
# =========================================================================================
ADV = {'1': '3V3_D', '2': 'Y2_T', '3': 'Y3_T', '4': 'Y4_T', '5': '1V8', '6': 'GND', '7': 'Y5_T', '8': 'Y6_T',
       '9': 'Y7_T', '10': 'GND', '11': 'SDA', '12': 'SCL', '13': 'CLK27', '14': 'ADV_RESET', '15': 'GND',
       '16': 'EXT_LF', '17': '1V8_P', '18': 'GND', '19': '3V3_A', '20': 'DAC_R', '21': 'DAC_B',
       '22': 'DAC_G', '23': 'COMP', '24': 'RSET', '25': 'ADV_SFL', '26': 'ADV_VS', '27': 'ADV_HS',
       '28': '1V8', '29': 'GND', '30': 'Y0_T', '31': 'Y1_T', '32': 'GND', '33': 'GND'}
part('U7', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm_ThermalVias', 'ADV7391', 42.0, 40.0, 0, ADV,
     'ADV7391BCPZ', 'C662283')
C('C27', '100nF', '3V3_D', 'GND', 37.3, 37.2, 180, mpn=CAP100N, note='VDD_IO pin 1')
C('C28', '100nF', '1V8', 'GND', 37.1, 40.5, 180, mpn=CAP100N, note='VDD pin 5 (fed through escape via)')
C('C29', '100nF', '1V8', 'GND', 42.0, 34.6, 90, mpn=CAP100N, note='VDD pin 28')
C('C32', '100nF', '3V3_A', 'GND', 47.6, 42.0, 270, mpn=CAP100N, note='VAA pin 19')
C('C33', '10uF', '3V3_A', 'GND', 49.6, 42.0, 270, C0805, CAP10U)
C('C30', '100nF', '1V8_P', 'GND', 46.4, 46.0, 270, mpn=CAP100N, note='PVDD pin 17')
C('C31', '1uF', '1V8_P', 'GND', 48.0, 46.0, 270, mpn=CAP1U)
C('C34', '12nF C0G', 'EXT_LF', '1V8_P', 44.6, 46.0, 270, mpn='GRM1885C1H123JA01D', note='PLL loop filter to PVDD')
R('R22', '169', 'EXT_LF', 'LF_MID', 44.6, 49.0, 270, 'RC0603FR-07169RL', note='PLL loop filter')
C('C35', '150nF', 'LF_MID', '1V8_P', 46.4, 49.0, 90, mpn='CL10B154KB8NNNC', note='PLL loop filter to PVDD')
C('C36', '2.2nF C0G', 'COMP', '3V3_A', 48.4, 37.6, 90, mpn='GRM1885C1H222JA01D', note='COMP to VAA')
R('R23', '510', 'RSET', 'GND', 46.6, 35.1, 0, 'RC0603FR-07510RL', note='full-drive DACs')
R('R24', '10k', 'ADV_RESET', 'GND', 41.0, 47.6, 90, '0603WAF1002T5E')
R('R25', '10k', 'ADV_HS', '3V3_D', 43.8, 32.8, 90, '0603WAF1002T5E')
R('R26', '10k', 'ADV_VS', '3V3_D', 45.4, 32.8, 90, '0603WAF1002T5E')
R('R27', '10k', 'ADV_SFL', 'GND', 47.0, 32.8, 90, '0603WAF1002T5E')
R('R28', '2.2k', 'SDA', '3V3_D', 36.0, 47.6, 90, '0603WAF2201T5E')
R('R29', '2.2k', 'SCL', '3V3_D', 37.6, 47.6, 90, '0603WAF2201T5E')

# DAC outputs: 75 R to ground at the DAC (with the monitor's own ~78 R that makes the 37.5 R
# full-drive load), then a 3rd-order 15 MHz low-pass (150 pF, 1.5 uH, 150 pF) for the 216 MHz images.
for i, col in enumerate(('G', 'B', 'R')):
    yy = 36.4 + i * 3.4
    d, o = f'DAC_{col}', f'{col}_DEC'
    R(f'R{30+i}', '75', d, 'GND', 52.2, yy, 90, 'RC0603FR-0775RL')
    C(f'C{37+2*i}', '150pF C0G', d, 'GND', 53.9, yy, 90, mpn='0603CG151J500NT')
    part(f'L{2+i}', 'Inductor_SMD:L_0805_2012Metric', '1.5uH', 56.6, yy, 0, {'1': d, '2': o}, 'LQM21NN1R5K10D')
    C(f'C{38+2*i}', '150pF C0G', o, 'GND', 59.4, yy, 90, mpn='0603CG151J500NT')

# =========================================================================================
# CSYNC for decoded video: HV_XOR = HSYNC ^ VSYNC; CSYNC_XOR = HV_XOR ^ CSYNC_POL (Pico)
# =========================================================================================
part('U9', 'Package_TO_SOT_SMD:SOT-23-5', '74LVC1G86', 34, 22.5, 0,
     {'1': 'TVP_HS', '2': 'TVP_VS', '3': 'GND', '4': 'HV_XOR', '5': '3V3_D'}, 'SN74LVC1G86DBVR')
C('C43', '100nF', '3V3_D', 'GND', 34, 19.5, 0, mpn=CAP100N)
part('U10', 'Package_TO_SOT_SMD:SOT-23-5', '74LVC1G86', 39, 22.5, 0,
     {'1': 'HV_XOR', '2': 'CSYNC_POL', '3': 'GND', '4': 'CSYNC_XOR', '5': '3V3_D'}, 'SN74LVC1G86DBVR')
C('C44', '100nF', '3V3_D', 'GND', 39, 19.5, 0, mpn=CAP100N)
R('R33', '10k', 'CSYNC_POL', 'GND', 39, 25.6, 0, '0603WAF1002T5E')
part('JP1', 'Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm', 'CSYNC SRC', 44, 24.5, 0,
     {'1': 'CSYNC_XOR', '2': 'CSYNC_DEC', '3': 'CSYNC_PIO'}, bom=False,
     note='1-2 (default): XOR gates; 2-3: Pico PIO csync')

# =========================================================================================
# SOURCE SWITCH: SN74CBT3257 (B1 = IIgs, B2 = decoder, A = to CRT board). S low = IIgs.
# =========================================================================================
part('U8', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', 'SN74CBT3257', 66.5, 35, 0,
     {'1': 'SRC_SEL', '2': 'R_IIGS', '3': 'R_DEC', '4': 'R_OUT', '5': 'G_IIGS', '6': 'G_DEC', '7': 'G_OUT',
      '8': 'GND', '9': 'B_OUT', '10': 'B_DEC', '11': 'B_IIGS', '12': 'SYNC_SEL', '13': 'CSYNC_DEC',
      '14': 'SYNC_IIGS', '15': 'GND', '16': 'VSYS'}, 'SN74CBT3257DR')
C('C45', '100nF', 'VSYS', 'GND', 72.0, 30.5, 90, mpn=CAP100N)
R('R34', '10k', 'SRC_SEL', 'GND', 61.0, 30.5, 90, '0603WAF1002T5E', note='default = IIgs if the Pico is not running')
part('U11', 'Package_TO_SOT_SMD:SOT-23-5', '74AHCT1G125', 78, 22, 0,
     {'1': 'GND', '2': 'SYNC_SEL', '3': 'GND', '4': 'SYNC_DRV', '5': 'VSYS'}, 'SN74AHCT1G125DBVR')
C('C46', '100nF', 'VSYS', 'GND', 78, 19, 0, mpn=CAP100N)
R('R35', '47', 'SYNC_DRV', 'SYNC_OUT', 82.5, 22, 0, '0603WAF470JT5E')
part('U12', 'Package_TO_SOT_SMD:SOT-23-5', '74LVC1G17', 63, 18, 0,
     {'2': 'SYNC_IIGS', '3': 'GND', '4': 'IIGS_DET', '5': '3V3_D'}, 'SN74LVC1G17DBVR')
C('C47', '100nF', '3V3_D', 'GND', 63, 15, 0, mpn=CAP100N)
R('R36', '10k', 'SYNC_IIGS', 'GND', 59.5, 18, 90, '0603WAF1002T5E', note='reads low when no IIgs')

part('U14', 'Package_TO_SOT_SMD:SOT-23-6', 'SRV05-4', 66.5, 12, 0,
     {'1': 'R_IIGS', '2': 'GND', '3': 'G_IIGS', '4': 'B_IIGS', '6': 'SYNC_IIGS'}, 'SRV05-4-P-T7',
     note='ESD on rear 15-pin lines; pin 5 (VP) deliberately unconnected')
# IIgs in (from the 15-pin socket harness) and out (to CRT board C1). C1 pin numbering.
C1PINS = lambda s, r, g, b: {'1': s, '3': r, '4': 'GND', '5': g, '6': 'GND', '7': b, '8': 'GND', '9': 'GND'}
part('J1', 'Connector_JST:JST_XH_B9B-XH-A_1x09_P2.50mm_Vertical', 'FROM 15-PIN (IIgs)', 57, 5, 0,
     C1PINS('SYNC_IIGS', 'R_IIGS', 'G_IIGS', 'B_IIGS'), 'B9B-XH-A(LF)(SN)',
     note='1 SYNC, 3 R, 5 G, 7 B, 4/6/8/9 GND, 2 NC (same as CRT board C1)')
part('J2', 'Connector_JST:JST_XH_B9B-XH-A_1x09_P2.50mm_Vertical', 'TO CRT BOARD C1', 83.0, 5, 0,
     C1PINS('SYNC_OUT', 'R_OUT', 'G_OUT', 'B_OUT'), 'B9B-XH-A(LF)(SN)',
     note='1 SYNC, 3 R, 5 G, 7 B, 4/6/8/9 GND, 2 NC')

# =========================================================================================
# CONTROL: Raspberry Pi Pico (USB at the right board edge), switch and LED headers
# =========================================================================================
PICO = {'39': 'VSYS', '6': 'SDA', '7': 'SCL', '9': 'TVP_RESETB', '10': 'TVP_PDN', '11': 'ADV_RESET',
        '12': 'SRC_SEL', '14': 'VIN_SEL', '15': 'CSYNC_POL', '17': 'IIGS_DET', '19': 'SW_IIGS',
        '20': 'SW_VID', '21': 'LED_IIGS_G', '22': 'LED_VID_G', '24': 'TVP_HS', '25': 'TVP_VS',
        '26': 'CSYNC_PIO', '27': 'ADV_HS', '29': 'ADV_VS'}
for g in ('3', '8', '13', '18', '23', '28', '33', '38'): PICO[g] = 'GND'
# module rotated so USB points +X: footprint origin is the module corner, rotation -90 deg
part('U13', 'a2m6014:RPi_Pico_TH', 'Raspberry Pi Pico', 55.0 + 51.0, 46.0, 270, PICO, 'SC0915',
     note='Raspberry Pi Pico (RP2040); hand-solder or socket', bom=True)
part('J6', 'Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical', 'SWITCH', 12, 64, 0,
     {'1': 'SW_IIGS', '2': 'GND', '3': 'SW_VID'}, 'B3B-XH-A(LF)(SN)', note='ON-OFF-ON toggle: up IIgs, centre Auto, down Video')
part('J7', 'Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical', 'LEDS', 24, 64, 0,
     {'1': 'LED_IIGS', '2': 'LED_VID', '3': 'GND'}, 'B3B-XH-A(LF)(SN)', note='optional panel LEDs (anodes on 1/2)')
R('R37', '330', 'LED_IIGS_G', 'LED_IIGS', 24, 59.5, 0, '0603WAF3300T5E')
R('R38', '330', 'LED_VID_G', 'LED_VID', 27.5, 59.5, 0, '0603WAF3300T5E')

# test points and mounting holes
for i, (n, x, y) in enumerate((('VSYS', 53.0, 10.0), ('3V3_D', 31.0, 17.8), ('1V8', 53.0, 17.8),
                               ('CSYNC_DEC', 47.5, 24.5), ('GND', 62.5, 43.6))):
    part(f'TP{i+1}', 'TestPoint:TestPoint_Pad_1.0x1.0mm', n, x, y, 0, {'1': n}, bom=False)
for i, (x, y) in enumerate(((3.5, 3.5), (3.5, 65.5), (104.5, 14), (50, 65.5))):
    part(f'H{i+1}', 'MountingHole:MountingHole_3.2mm_M3', 'M3', x, y, 0, {}, bom=False)

# =========================================================================================
# board outline, GND plane on In1.Cu
# =========================================================================================
def edge(x1, y1, x2, y2):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(x1, y1)); s.SetEnd(P(x2, y2)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    board.Add(s)
for a in ((0, 0, BW, 0), (BW, 0, BW, BH), (BW, BH, 0, BH), (0, BH, 0, 0)): edge(*a)

def zone(layer, netname, prio=0):
    z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(net(netname))
    o = z.Outline(); o.NewOutline()
    for (x, y) in ((0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)):
        o.Append(mm(OX + x), mm(OY + y))
    z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.25)); z.SetThermalReliefSpokeWidth(mm(0.35))
    z.SetAssignedPriority(prio); board.Add(z)
zone(pcbnew.In1_Cu, 'GND')

# silkscreen title
t = pcbnew.PCB_TEXT(board)
t.SetText('A2M6014 composite / S-Video board  rev 1.0\nSegaKid32X  2026-12-09')
t.SetPosition(P(27, 53)); t.SetLayer(pcbnew.F_SilkS)
t.SetTextSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2))); t.SetTextThickness(mm(0.18)); board.Add(t)

board.Save(OUT)

# project file with net classes (power nets wider, video nets 0.3 mm)
pro = {
  "board": {"design_settings": {"defaults": {}, "rules": {
      "min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
      "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_copper_edge_clearance": 0.3,
      "min_via_annular_width": 0.1, "min_silk_clearance": 0.0, "min_text_height": 0.8, "min_text_thickness": 0.08,
      "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1, "min_resolved_spokes": 1,
      "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True, "max_error": 0.005}}},
  "meta": {"filename": "a2m6014_video.kicad_pro", "version": 1},
  "net_settings": {
    "classes": [
      dict(name=n, clearance=c, track_width=w, via_diameter=vd, via_drill=vdr,
           microvia_diameter=0.3, microvia_drill=0.1, diff_pair_gap=0.25, diff_pair_via_gap=0.25,
           diff_pair_width=0.2, bus_width=12, wire_width=6, line_style=0,
           pcb_color="rgba(0, 0, 0, 0.000)", schematic_color="rgba(0, 0, 0, 0.000)")
      for (n, c, w, vd, vdr) in (("Default", 0.15, 0.2, 0.5, 0.25), ("Power", 0.2, 0.6, 0.8, 0.4),
                                 ("Supply", 0.15, 0.3, 0.5, 0.25), ("Video", 0.15, 0.25, 0.5, 0.25),
                                 ("GND", 0.15, 0.3, 0.5, 0.25))
    ],
    "meta": {"version": 3}, "net_colors": None, "netclass_assignments": None,
    "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in
        ("VIN_RAW", "VIN_F", "VIN_P", "V5_BUCK", "BUCK_SW", "VSYS")] +
      [{"netclass": "Supply", "pattern": p} for p in ("3V3_D", "3V3_A", "1V8", "1V8_A", "1V8_P")] +
      [{"netclass": "GND", "pattern": "GND"}] +
      [{"netclass": "Video", "pattern": p} for p in
        ("CVBS_IN", "CVBS_H", "CVBS_AC", "Y_IN", "Y_H", "C_IN", "C_H", "C_AC", "AIP1A", "AIP1B",
         "DAC_R", "DAC_G", "DAC_B", "R_DEC", "G_DEC", "B_DEC", "R_IIGS", "G_IIGS", "B_IIGS",
         "R_OUT", "G_OUT", "B_OUT")]
  },
}
json.dump(pro, open(OUT.replace('.kicad_pcb', '.kicad_pro'), 'w'), indent=2)
json.dump(PARTS, open(os.path.join(HERE, 'parts.json'), 'w'), indent=1)
print('saved', OUT, len(PARTS), 'parts', len(NETS), 'nets')
