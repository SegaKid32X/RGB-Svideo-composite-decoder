#!/usr/bin/env python3
"""
Composite / S-Video -> RGB SCART decoder box. Generates scart_decoder.kicad_pcb (+ .kicad_pro)
from the netlist and placement below.

Signal path:
  RCA composite / mini-DIN S-Video -> 37.4+37.4 R terminations -> TVP5150AM1 (NTSC/PAL decoder)
  -> 8-bit BT.656 -> ADV7391 (SD encoder, RGB out, full-drive DACs) -> LC filters
  -> SCART: R 15, G 11, B 7 (0.7 Vpp / 75 R, back-terminated), csync 19 + 20 (270 R from 3.3 V
  logic: ~0.7 V into a TV's 75 R, ~3.3 V into a high-impedance monitor input), blanking 16
  (~2 V into 75 R), audio L/R pass-through on 3/1 (optional 6/2 via solder jumpers).
  csync = TVP5150 HSYNC xor VSYNC, polarity fixed negative by the Pico.
Controller: Raspberry Pi Pico or a pin-compatible clone, on headers.
Front panel: MENU/UP/DOWN buttons and two LEDs on the board; the same signals plus a separate I2C
bus (Pico I2C1) for an optional OLED on a keyed 2x5 header (J7) and a 4-pin OLED header (J10).
The panel side runs from the Pico's own 3V3 output.
Power: USB-C 5 V (power only) -> PTC -> TVS -> Schottky -> VSYS -> LDOs (3.3 V digital,
3.3 V analog, 1.8 V). The Pico's own USB can also power the board.
SCART pin conventions follow SegaKid32X/Commodore-1960-Scart.
"""
import os, json, pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
KLIB = os.environ.get('KICAD_FOOTPRINTS', '/usr/share/kicad/footprints')
LIBNAME = 'scart_decoder'
LLIB = os.path.join(HERE, 'lib', LIBNAME + '.pretty')
OUT = os.path.join(HERE, 'scart_decoder.kicad_pcb')
BW, BH = 100.0, 80.0          # board size, mm
OX, OY = 100.0, 100.0         # board origin in KiCad coordinates
DX, DY = 8.0, -8.0            # offset applied to the decoder/encoder core (kept from rev 1.0)

def mm(v): return pcbnew.FromMM(v)
def P(x, y): return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
def S(x, y): return (x + DX, y + DY)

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
    path = LLIB if lib == LIBNAME else os.path.join(KLIB, lib + '.pretty')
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

R0603 = 'Resistor_SMD:R_0603_1608Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
def R(ref, val, a, b, x, y, rot=0, mpn='', note=''):
    return part(ref, R0603, val, x, y, rot, {'1': a, '2': b}, mpn or f'0603 {val} 1%', note=note)
def C(ref, val, a, b, x, y, rot=0, fp=C0603, mpn='', note=''):
    return part(ref, fp, val, x, y, rot, {'1': a, '2': b}, mpn or val, note=note)
def Rs(ref, val, a, b, xy, rot=0, mpn='', note=''): return R(ref, val, a, b, *S(*xy), rot, mpn, note)
def Cs(ref, val, a, b, xy, rot=0, fp=C0603, mpn='', note=''): return C(ref, val, a, b, *S(*xy), rot, fp, mpn, note)

CAP100N = 'CL10B104KB8NNNC'   # 100 nF 50 V X7R 0603
CAP1U   = 'CL10A105KB8NNNC'   # 1 uF 25 V X5R 0603
CAP10U  = 'CL21A106KAYNNNE'   # 10 uF 25 V X5R 0805
CAP22U  = 'CL21A226MAQNNNE'   # 22 uF 25 V X5R 0805
JP_ON = 'Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm'
JP_OFF = 'Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm'

# =========================================================================================
# CONNECTORS ON THE BOARD EDGES
# left: S-Video, composite, audio L, audio R, Pico USB   right: SCART   bottom: USB-C power
# =========================================================================================
part('J1', f'{LIBNAME}:MiniDIN-4_CUI_MD-40S_Horizontal', 'S-VIDEO', 0, 10, 90,
     {'1': 'GND', '2': 'GND', '3': 'Y_IN', '4': 'C_IN', 'SH': 'GND'}, 'MD-40S',
     note='4-pin mini-DIN, right angle (Same Sky/CUI MD-40S or equivalent)')
RCA = (('J3', 'VIDEO', 26.5, 'CVBS_IN', 'RCJ-044', 'yellow'),
       ('J4', 'AUDIO L', 39.5, 'AUD_L', 'RCJ-043', 'white'),
       ('J5', 'AUDIO R', 52.5, 'AUD_R', 'RCJ-042', 'red'))
for ref, val, yc, sig, mpn, col in RCA:
    part(ref, f'{LIBNAME}:RCA_CUI_RCJ-04x_Horizontal', val, 0, yc, 180, {'1': 'GND', '2': sig}, mpn,
         lcsc='C4992759' if mpn == 'RCJ-041' else '', note=f'RCA jack, {col} (Same Sky/CUI {mpn})')
part('J2', 'Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical', 'S-VIDEO AUX', 17, 3.6, 0,
     {'1': 'Y_IN', '2': 'GND', '3': 'C_IN', '4': 'GND'}, 'B4B-XH-A(LF)(SN)', bom=False,
     note='optional: panel-mount S-Video jack instead of J1 (1 Y, 2 GND, 3 C, 4 GND)')

# SCART output (pin field as SegaKid32X/Commodore-1960-Scart, verified against 3 other footprints)
SCART = {'1': 'AUD_R', '3': 'AUD_L', '4': 'GND', '5': 'GND', '7': 'B_DEC', '9': 'GND', '11': 'G_DEC',
         '13': 'GND', '14': 'GND', '15': 'R_DEC', '16': 'S_BLANK', '17': 'GND', '18': 'GND', '19': 'S_SYNC19',
         '20': 'S_SYNC20', '21': 'GND', '2': 'S_AUDR_IN', '6': 'S_AUDL_IN', 'MP': 'GND'}
part('J8', f'{LIBNAME}:SCART_Female_RightAngle_RGBmux14B', 'SCART OUT', BW, 40, 270, SCART,
     'SCART female, right angle PCB (same part as on the 1960 adapter)',
     note='RGB 15/11/7, csync 19 (+20), blanking 16, audio 1/3 (+2/6)')

# =========================================================================================
# POWER: USB-C 5 V (power only) -> PTC -> TVS -> Schottky -> VSYS; Pico USB also feeds VSYS
# =========================================================================================
UX = 66.0
part('J6', 'Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal', 'USB-C 5V', UX, BH - 2.825, 0,
     {'A5': 'CC1', 'B5': 'CC2', 'A9': 'VBUS', 'B9': 'VBUS', 'A12': 'GND', 'B12': 'GND', 'S1': 'GND'},
     'USB4125-GF-A', note='power only; 5.1k CC pull-downs = 5 V sink')
R('R40', '5.1k', 'CC1', 'GND', UX - 4.6, 70.4, 90, '0603WAF5101T5E')
R('R41', '5.1k', 'CC2', 'GND', UX + 4.6, 70.4, 90, '0603WAF5101T5E')
part('F1', 'Fuse:Fuse_1206_3216Metric', '0.5A PTC', 75.0, 73.0, 0, {'1': 'VBUS', '2': 'V5_IN'}, '1206L050YR',
     note='resettable fuse, 0.5 A hold')
part('D1', 'Diode_SMD:D_SMA', 'SMAJ5.0A', 81.0, 73.0, 0, {'1': 'V5_IN', '2': 'GND'}, 'SMAJ5.0A', note='TVS, cathode to +5 V')
C('C1', '22uF', 'V5_IN', 'GND', 77.0, 69.6, 0, C0805, CAP22U)
C('C2', '100nF', 'V5_IN', 'GND', 77.0, 76.4, 0, mpn=CAP100N)
part('D3', 'Diode_SMD:D_SOD-123', 'B5819W', 86.5, 69.6, 180, {'1': 'VSYS', '2': 'V5_IN'}, 'B5819W',
     note='Schottky OR with the Pico USB')
C('C6', '10uF', 'VSYS', 'GND', 91.0, 69.6, 90, C0805, CAP10U)

# LDOs (TLV755P, SOT-23-5: 1 IN, 2 GND, 3 EN, 4 NC, 5 OUT), row at y = 50
part('U2', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75533 (3V3_D)', 46, 50, 0,
     {'1': 'VSYS', '2': 'GND', '3': 'VSYS', '5': '3V3_D'}, 'TLV75533PDBVR')
C('C7', '1uF', 'VSYS', 'GND', 43, 50, 90, mpn=CAP1U)
C('C8', '10uF', '3V3_D', 'GND', 49.5, 50, 90, C0805, CAP10U)
part('U3', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75533 (3V3_A)', 56, 50, 0,
     {'1': 'VSYS', '2': 'GND', '3': 'VSYS', '5': '3V3_A'}, 'TLV75533PDBVR')
C('C9', '1uF', 'VSYS', 'GND', 53, 50, 90, mpn=CAP1U)
C('C10', '10uF', '3V3_A', 'GND', 59.5, 50, 90, C0805, CAP10U)
part('U4', 'Package_TO_SOT_SMD:SOT-23-5', 'TLV75518 (1V8)', 66, 50, 0,
     {'1': '3V3_D', '2': 'GND', '3': '3V3_D', '5': '1V8'}, 'TLV75518PDBVR')
C('C11', '1uF', '3V3_D', 'GND', 63, 50, 90, mpn=CAP1U)
C('C12', '10uF', '1V8', 'GND', 69.5, 50, 90, C0805, CAP10U)
part('FB1', 'Inductor_SMD:L_0603_1608Metric', '600R@100MHz', *S(19.5, 24.8), 90, {'1': '1V8', '2': '1V8_A'}, 'BLM18PG601SN1D')
Cs('C13', '10uF', '1V8_A', 'GND', (20.5, 21.6), 0, C0805, CAP10U)
part('FB2', 'Inductor_SMD:L_0603_1608Metric', '600R@100MHz', *S(49.6, 49.6), 0, {'1': '1V8', '2': '1V8_P'}, 'BLM18PG601SN1D')
Cs('C14', '10uF', '1V8_P', 'GND', (51.0, 47.0), 90, C0805, CAP10U)

# =========================================================================================
# INPUT FRONT END: 75 R terminations split 37.4+37.4 (halves the level into the TVP5150's
# 0.75 Vpp range, as on TI's EVM); composite and chroma AC-coupled before the TS5A3159A
# =========================================================================================
R('R5', '37.4', 'C_IN', 'C_H', 16.0, 8.3, 0, 'RC0603FR-0737R4L')
R('R6', '37.4', 'C_H', 'GND', 18.8, 10.6, 90, 'RC0603FR-0737R4L')
R('R3', '37.4', 'Y_IN', 'Y_H', 16.0, 14.4, 0, 'RC0603FR-0737R4L')
R('R4', '37.4', 'Y_H', 'GND', 18.8, 16.7, 90, 'RC0603FR-0737R4L')
R('R1', '37.4', 'CVBS_IN', 'CVBS_H', 16.0, 26.5, 0, 'RC0603FR-0737R4L')
R('R2', '37.4', 'CVBS_H', 'GND', 18.8, 28.8, 90, 'RC0603FR-0737R4L')
C('C48', '100nF', 'C_H', 'C_AC', 21.8, 10.2, 90, mpn=CAP100N, note='S-Video C coupling (before switch)')
C('C16', '100nF', 'Y_H', 'AIP1A', 22.0, 15.2, 0, mpn=CAP100N, note='S-Video Y -> AIP1A')
C('C17', '100nF', 'CVBS_H', 'CVBS_AC', 21.8, 26.0, 90, mpn=CAP100N, note='composite coupling (before switch)')
# TS5A3159A (SOT-23-6): 1 NO, 2 GND, 3 NC, 4 COM, 5 V+, 6 IN.  IN low = composite (NC).
part('U5', 'Package_TO_SOT_SMD:SOT-23-6', 'TS5A3159A', 24.2, 20.0, 0,
     {'1': 'C_AC', '2': 'GND', '3': 'CVBS_AC', '4': 'AIP1B', '5': '3V3_D', '6': 'VIN_SEL'}, 'TS5A3159ADBVR')
C('C15', '100nF', '3V3_D', 'GND', 24.2, 17.0, 0, mpn=CAP100N)
R('R7', '10k', 'VIN_SEL', 'GND', 24.2, 23.0, 0, '0603WAF1002T5E')

# =========================================================================================
# DECODER: TVP5150AM1 (U6, TQFP-32 5x5 0.5 mm)  -- same circuit and relative layout as rev 1.0
# =========================================================================================
TVP = {'1': 'AIP1A', '2': 'AIP1B', '3': 'GND', '4': '1V8_A', '5': 'XTAL1', '6': 'XTAL2', '7': 'GND',
       '8': 'TVP_RESETB', '9': 'SCLK_T', '10': '3V3_D', '11': 'Y7_T', '12': 'Y6_T', '13': 'Y5_T',
       '14': 'Y4_T', '15': 'Y3_T', '16': 'Y2_T', '17': 'Y1_T', '18': 'Y0_T', '19': 'GND', '20': '1V8',
       '21': 'SCL', '22': 'SDA', '23': None, '24': 'TVP_VS', '25': 'TVP_HS', '26': None,
       '27': 'TVP_INT', '28': 'TVP_PDN', '29': 'REFP', '30': 'REFM', '31': 'GND', '32': '1V8_A'}
part('U6', 'Package_QFP:LQFP-32_5x5mm_P0.5mm', 'TVP5150AM1', *S(27, 32), 0, TVP, 'TVP5150AM1IPBSR', 'C330404')
part('Y1', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', '14.31818MHz', *S(19.5, 37.8), 0,
     {'1': 'XTAL1', '2': 'GND', '3': 'XTAL2', '4': 'GND'}, 'ABM8-14.31818MHZ-B2-T', note='CL 18 pF, +/-50 ppm or better')
Cs('C18', '33pF', 'XTAL1', 'GND', (16.3, 37.8), 90, mpn='0603CG330J500NT')
Cs('C19', '33pF', 'XTAL2', 'GND', (22.8, 37.8), 90, mpn='0603CG330J500NT')
Rs('R8', '100k', 'XTAL1', 'XTAL2', (19.5, 41.0), 0, '0603WAF1003T5E')
Cs('C20', '1uF', 'REFP', 'GND', (26.8, 25.3), 90, mpn=CAP1U)
Cs('C21', '1uF', 'REFM', 'GND', (25.1, 25.3), 90, mpn=CAP1U)
Cs('C22', '1uF', 'REFP', 'REFM', (26.0, 22.6), 0, mpn=CAP1U)
Cs('C23', '100nF', '1V8_A', 'GND', (23.4, 25.3), 90, mpn=CAP100N, note='CH_AVDD pin 32')
Cs('C24', '100nF', '1V8_A', 'GND', (21.3, 31.5), 180, mpn=CAP100N, note='PLL_AVDD pin 4')
Cs('C25', '100nF', '1V8', 'GND', (33.0, 31.0), 90, mpn=CAP100N, note='DVDD pin 20')
Cs('C26', '100nF', '3V3_D', 'GND', (22.0, 43.4), 0, mpn=CAP100N, note='IO_DVDD pin 10')
Rs('R9', '10k', 'TVP_RESETB', 'GND', (18.3, 34.6), 0, '0603WAF1002T5E')
Rs('R10', '10k', 'TVP_PDN', '3V3_D', (28.5, 25.3), 90, '0603WAF1002T5E')
Rs('R11', '10k', 'Y7_T', 'GND', (28.6, 43.6), 90, '0603WAF1002T5E', note='I2CSEL=0 -> TVP5150 at 0xB8')
Rs('R12', '10k', 'TVP_INT', 'GND', (30.2, 25.3), 90, '0603WAF1002T5E')
Rs('R21', '33', 'SCLK_T', 'CLK27', (24.4, 38.6), 270, '0603WAF330JT5E')

# =========================================================================================
# ENCODER: ADV7391 (U7, LFCSP-32 5x5), SD RGB out, full-drive DACs (RSET 510 R, 37.5 R load)
# =========================================================================================
ADV = {'1': '3V3_D', '2': 'Y2_T', '3': 'Y3_T', '4': 'Y4_T', '5': '1V8', '6': 'GND', '7': 'Y5_T', '8': 'Y6_T',
       '9': 'Y7_T', '10': 'GND', '11': 'SDA', '12': 'SCL', '13': 'CLK27', '14': 'ADV_RESET', '15': 'GND',
       '16': 'EXT_LF', '17': '1V8_P', '18': 'GND', '19': '3V3_A', '20': 'DAC_R', '21': 'DAC_B',
       '22': 'DAC_G', '23': 'COMP', '24': 'RSET', '25': 'ADV_SFL', '26': 'ADV_VS', '27': 'ADV_HS',
       '28': '1V8', '29': 'GND', '30': 'Y0_T', '31': 'Y1_T', '32': 'GND', '33': 'GND'}
part('U7', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm_ThermalVias', 'ADV7391', *S(42.0, 40.0), 0, ADV,
     'ADV7391BCPZ', 'C662283')
Cs('C27', '100nF', '3V3_D', 'GND', (37.3, 37.2), 180, mpn=CAP100N, note='VDD_IO pin 1')
Cs('C28', '100nF', '1V8', 'GND', (37.1, 40.5), 180, mpn=CAP100N, note='VDD pin 5 (fed through escape via)')
Cs('C29', '100nF', '1V8', 'GND', (42.0, 34.6), 90, mpn=CAP100N, note='VDD pin 28')
Cs('C32', '100nF', '3V3_A', 'GND', (47.6, 42.0), 270, mpn=CAP100N, note='VAA pin 19')
Cs('C33', '10uF', '3V3_A', 'GND', (49.6, 42.0), 270, C0805, CAP10U)
Cs('C30', '100nF', '1V8_P', 'GND', (46.4, 46.0), 270, mpn=CAP100N, note='PVDD pin 17')
Cs('C31', '1uF', '1V8_P', 'GND', (48.0, 46.0), 270, mpn=CAP1U)
Cs('C34', '12nF C0G', 'EXT_LF', '1V8_P', (44.6, 46.0), 270, mpn='GRM1885C1H123JA01D', note='PLL loop filter to PVDD')
Rs('R22', '169', 'EXT_LF', 'LF_MID', (44.6, 49.0), 270, 'RC0603FR-07169RL', note='PLL loop filter')
Cs('C35', '150nF', 'LF_MID', '1V8_P', (46.4, 49.0), 90, mpn='CL10B154KB8NNNC', note='PLL loop filter to PVDD')
Cs('C36', '2.2nF C0G', 'COMP', '3V3_A', (48.4, 37.6), 90, mpn='GRM1885C1H222JA01D', note='COMP to VAA')
Rs('R23', '510', 'RSET', 'GND', (46.6, 35.1), 0, 'RC0603FR-07510RL', note='full-drive DACs')
Rs('R24', '10k', 'ADV_RESET', 'GND', (41.0, 47.6), 90, '0603WAF1002T5E')
Rs('R25', '10k', 'ADV_HS', '3V3_D', (43.8, 32.8), 90, '0603WAF1002T5E')
Rs('R26', '10k', 'ADV_VS', '3V3_D', (45.4, 32.8), 90, '0603WAF1002T5E')
Rs('R27', '10k', 'ADV_SFL', 'GND', (47.0, 32.8), 90, '0603WAF1002T5E')
Rs('R28', '2.2k', 'SDA', '3V3_D', (36.0, 47.6), 90, '0603WAF2201T5E')
Rs('R29', '2.2k', 'SCL', '3V3_D', (37.6, 47.6), 90, '0603WAF2201T5E')

# DAC outputs: 75 R shunt at the DAC (the source/back termination; the TV/monitor's 75 R input is
# the other half of the 37.5 R full-drive load), then a 3rd-order ~15 MHz low-pass for the 216 MHz images.
for i, col in enumerate(('G', 'B', 'R')):
    yy = 36.4 + i * 3.4
    d, o = f'DAC_{col}', f'{col}_DEC'
    Rs(f'R{30+i}', '75', d, 'GND', (52.2, yy), 90, 'RC0603FR-0775RL')
    Cs(f'C{37+2*i}', '150pF C0G', d, 'GND', (53.9, yy), 90, mpn='0603CG151J500NT')
    part(f'L{2+i}', 'Inductor_SMD:L_0805_2012Metric', '1.5uH', *S(56.6, yy), 0, {'1': d, '2': o}, 'LQM21NN1R5K10D')
    Cs(f'C{38+2*i}', '150pF C0G', o, 'GND', (59.4, yy), 90, mpn='0603CG151J500NT')

# =========================================================================================
# CSYNC: HV_XOR = HSYNC ^ VSYNC; CSYNC = HV_XOR ^ CSYNC_POL (Pico sets negative-going sync).
# Drives SCART 19 (standard source pin, arrives on the far end's 20 through a crossed lead) and,
# through JP2, SCART 20 (for straight-wired leads), each via 270 R.
# =========================================================================================
part('U9', 'Package_TO_SOT_SMD:SOT-23-5', '74LVC1G86', *S(34, 22.5), 0,
     {'1': 'TVP_HS', '2': 'TVP_VS', '3': 'GND', '4': 'HV_XOR', '5': '3V3_D'}, 'SN74LVC1G86DBVR')
Cs('C43', '100nF', '3V3_D', 'GND', (34, 19.5), 0, mpn=CAP100N)
part('U10', 'Package_TO_SOT_SMD:SOT-23-5', '74LVC1G86', *S(39, 22.5), 0,
     {'1': 'HV_XOR', '2': 'CSYNC_POL', '3': 'GND', '4': 'CSYNC', '5': '3V3_D'}, 'SN74LVC1G86DBVR')
Cs('C44', '100nF', '3V3_D', 'GND', (39, 19.5), 0, mpn=CAP100N)
Rs('R33', '10k', 'CSYNC_POL', 'GND', (39, 25.6), 0, '0603WAF1002T5E')
R('R50', '270', 'CSYNC', 'S_SYNC19', 75.5, 53.5, 0, 'RC0603FR-07270RL', note='csync to SCART 19')
R('R51', '270', 'CSYNC', 'SYNC20_R', 75.5, 56.0, 0, 'RC0603FR-07270RL', note='csync to SCART 20')
part('JP2', JP_ON, 'SYNC->20', 75.5, 58.6, 0, {'1': 'SYNC20_R', '2': 'S_SYNC20'}, bom=False,
     note='bridged: csync also on SCART 20 (straight leads)')
# blanking / RGB select: ~2 V into the TV's 75 R
R('R52', '120', 'VSYS', 'BLANK_R', 75.5, 45.6, 0, '0603WAF1200T5E', note='SCART 16 blanking (RGB select)')
part('JP3', JP_ON, 'BLANK', 75.5, 48.2, 0, {'1': 'BLANK_R', '2': 'S_BLANK'}, bom=False,
     note='bridged: drive SCART 16; cut to leave it open')
# audio duplicates for straight-wired leads (open by default)
part('JP4', JP_OFF, 'L->6', 76.5, 17.0, 0, {'1': 'AUD_L', '2': 'S_AUDL_IN'}, bom=False,
     note='open: bridge to also put left audio on SCART 6')
part('JP5', JP_OFF, 'R->2', 76.5, 20.0, 0, {'1': 'AUD_R', '2': 'S_AUDR_IN'}, bom=False,
     note='open: bridge to also put right audio on SCART 2')

# =========================================================================================
# CONTROLLER: Raspberry Pi Pico or a pin-compatible clone, USB at the left board edge
# =========================================================================================
PICO = {'39': 'VSYS', '6': 'SDA', '7': 'SCL', '9': 'TVP_RESETB', '10': 'TVP_PDN', '11': 'ADV_RESET',
        '14': 'VIN_SEL', '15': 'CSYNC_POL', '19': 'BTN', '21': 'LED_SV_G', '22': 'LED_CV_G',
        '24': 'TVP_HS', '25': 'TVP_VS', '26': 'BTN_UP', '27': 'ADV_HS', '29': 'ADV_VS',
        '31': 'PSDA', '32': 'PSCL', '34': 'BTN_DN', '36': 'P3V3'}     # GP20 UP, GP26/27 I2C1, GP28 DOWN, 3V3 out
for g in ('3', '8', '13', '18', '23', '28', '33', '38'): PICO[g] = 'GND'
part('U13', f'{LIBNAME}:RPi_Pico_TH', 'Raspberry Pi Pico', 0.0, BH - 0.5, 90, PICO, 'SC0915',
     note='Pico, Pico W, Pico 2 or any pin-compatible 40-pin clone, on 2.54 mm headers')

# front panel. On the board: MENU / UP / DOWN buttons and the two input LEDs. J7 (keyed 2x5 box
# header) carries the same signals plus the panel I2C bus (GP26 SDA / GP27 SCL) and 3V3 for an OLED;
# J10 takes an OLED module directly. The panel side is powered from the Pico's 3V3 output.
SWFP = 'Button_Switch_SMD:SW_SPST_PTS645'
part('SW1', SWFP, 'MENU', 41.0, 5.0, 0, {'1': 'BTN', '2': 'GND'}, 'PTS645SM43SMTR92',
     note='press: swap input / next menu item; hold 1.5 s: Auto / leave menu; hold 5 s: picture position')
part('SW2', SWFP, 'UP', 51.5, 5.0, 0, {'1': 'BTN_UP', '2': 'GND'}, 'PTS645SM43SMTR92', note='picture menu up')
part('SW3', SWFP, 'DOWN', 62.0, 5.0, 0, {'1': 'BTN_DN', '2': 'GND'}, 'PTS645SM43SMTR92', note='picture menu down')
part('D5', 'LED_SMD:LED_0603_1608Metric', 'S-VIDEO', 58.9, 10.7, 180, {'1': 'GND', '2': 'LED_SV'}, '19-217/GHC-YR1S2/3T',
     note='green')
R('R53', '330', 'LED_SV_G', 'LED_SV', 62.4, 10.7, 0, '0603WAF3300T5E')
part('D6', 'LED_SMD:LED_0603_1608Metric', 'VIDEO', 58.9, 13.1, 180, {'1': 'GND', '2': 'LED_CV'}, '19-217/GHC-YR1S2/3T',
     note='green')
R('R54', '330', 'LED_CV_G', 'LED_CV', 62.4, 13.1, 0, '0603WAF3300T5E')
part('J7', 'Connector_IDC:IDC-Header_2x05_P2.54mm_Vertical', 'PANEL', 76.0, 6.6, 90,
     {'1': 'P3V3', '2': 'GND', '3': 'PSDA', '4': 'PSCL', '5': 'BTN', '6': 'BTN_UP', '7': 'BTN_DN', '8': 'GND',
      '9': 'LED_SV_X', '10': 'LED_CV_X'}, 'DS1013-10S', bom=False,
     note='optional front panel, keyed 2x5 2.54 mm box header: 1 3V3, 2 GND, 3 SDA, 4 SCL, 5 MENU, 6 UP, '
          '7 DOWN, 8 GND, 9 LED S-Video, 10 LED Video (anodes; 1k on the board)')
for i, (ref, val, a, b_, mpn, note) in enumerate((
        ('R55', '1k', 'LED_SV_G', 'LED_SV_X', '0603WAF1001T5E', 'panel LED'),
        ('R56', '1k', 'LED_CV_G', 'LED_CV_X', '0603WAF1001T5E', 'panel LED'),
        ('R57', '4.7k', 'PSDA', 'P3V3', '0603WAF4701T5E', 'panel I2C pull-up'),
        ('R58', '4.7k', 'PSCL', 'P3V3', '0603WAF4701T5E', 'panel I2C pull-up'),
        ('R59', '10k', 'BTN', 'P3V3', '0603WAF1002T5E', 'button pull-up'),
        ('R60', '10k', 'BTN_UP', 'P3V3', '0603WAF1002T5E', 'button pull-up'),
        ('R61', '10k', 'BTN_DN', 'P3V3', '0603WAF1002T5E', 'button pull-up'))):
    R(ref, val, a, b_, 65.2 + 1.9 * i, 12.3, 90, mpn, note=note)
C('C50', '1uF', 'P3V3', 'GND', 78.5, 12.3, 90, mpn=CAP1U, note='panel 3V3 decoupling')
part('J10', 'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical', 'OLED', 63.6, 16.3, 90,
     {'1': 'GND', '2': 'P3V3', '3': 'PSCL', '4': 'PSDA'}, 'PinHeader_1x04_2.54mm', bom=False,
     note='optional I2C OLED (SSD1306 0.96"/0.91" or SH1106 1.3"): GND VCC SCL SDA - check the module pin order')

# test points and mounting holes
for i, (n, x, y) in enumerate((('VSYS', 90.5, 74.5), ('3V3_D', 40.5, 53.5), ('1V8', 70.5, 53.5),
                               ('CSYNC', 71.0, 56.0), ('GND', 72.5, 61.5))):
    part(f'TP{i+1}', 'TestPoint:TestPoint_Pad_1.0x1.0mm', n, x, y, 0, {'1': n}, bom=False)
for i, (x, y) in enumerate(((31.5, 3.8), (96.5, 4.0), (96.5, 76.5), (55.5, 75.8))):
    part(f'H{i+1}', 'MountingHole:MountingHole_3.2mm_M3', 'M3', x, y, 0, {}, bom=False)

# =========================================================================================
# board outline (with the two edge notches each RCJ-04x jack needs), GND plane on In1.Cu
# =========================================================================================
def edge(x1, y1, x2, y2):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(x1, y1)); s.SetEnd(P(x2, y2)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    board.Add(s)
outline = [(0, 0), (BW, 0), (BW, BH), (0, BH)]
for _, _, yc, _, _, _ in sorted(RCA, key=lambda r: -r[2]):          # walk up the left edge
    for a, b in ((yc + 5.15, yc + 3.35), (yc - 3.35, yc - 5.15)):
        outline += [(0, a), (1.7, a), (1.7, b), (0, b)]
outline.append((0, 0))
for (x1, y1), (x2, y2) in zip(outline, outline[1:]):
    if (x1, y1) != (x2, y2): edge(x1, y1, x2, y2)

def zone(layer, netname):
    z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(net(netname))
    o = z.Outline(); o.NewOutline()
    for (x, y) in ((0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)):
        o.Append(mm(OX + x), mm(OY + y))
    z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.25)); z.SetThermalReliefSpokeWidth(mm(0.35))
    board.Add(z)
zone(pcbnew.In1_Cu, 'GND')

t = pcbnew.PCB_TEXT(board)
t.SetText('COMPOSITE / S-VIDEO -> RGB SCART  rev 2.1\nSegaKid32X  2026-12-10')
t.SetPosition(P(31.0, 46.0)); t.SetLayer(pcbnew.F_SilkS)
t.SetTextSize(pcbnew.VECTOR2I(mm(0.9), mm(0.9))); t.SetTextThickness(mm(0.15)); board.Add(t)
board.Save(OUT)

# project file: rules + net classes
CLASSES = (("Default", 0.15, 0.2, 0.5, 0.25), ("Power", 0.2, 0.6, 0.8, 0.4), ("Supply", 0.15, 0.3, 0.5, 0.25),
           ("Video", 0.15, 0.25, 0.5, 0.25), ("GND", 0.15, 0.3, 0.5, 0.25))
pro = {
  "board": {"design_settings": {"defaults": {}, "rules": {
      "min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
      "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_copper_edge_clearance": 0.3,
      "min_via_annular_width": 0.1, "min_silk_clearance": 0.0, "min_text_height": 0.8, "min_text_thickness": 0.08,
      "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1, "min_resolved_spokes": 1,
      "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True, "max_error": 0.005}}},
  "meta": {"filename": "scart_decoder.kicad_pro", "version": 1},
  "net_settings": {
    "classes": [dict(name=n, clearance=c, track_width=w, via_diameter=vd, via_drill=vdr, microvia_diameter=0.3,
                     microvia_drill=0.1, diff_pair_gap=0.25, diff_pair_via_gap=0.25, diff_pair_width=0.2, bus_width=12,
                     wire_width=6, line_style=0, pcb_color="rgba(0, 0, 0, 0.000)",
                     schematic_color="rgba(0, 0, 0, 0.000)") for (n, c, w, vd, vdr) in CLASSES],
    "meta": {"version": 3}, "net_colors": None, "netclass_assignments": None,
    "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in ("VBUS", "V5_IN", "VSYS", "BLANK_R", "S_BLANK")] +
      [{"netclass": "Supply", "pattern": p} for p in ("3V3_D", "3V3_A", "1V8", "1V8_A", "1V8_P", "P3V3")] +
      [{"netclass": "GND", "pattern": "GND"}] +
      [{"netclass": "Video", "pattern": p} for p in
        ("CVBS_IN", "CVBS_H", "CVBS_AC", "Y_IN", "Y_H", "C_IN", "C_H", "C_AC", "AIP1A", "AIP1B",
         "DAC_R", "DAC_G", "DAC_B", "R_DEC", "G_DEC", "B_DEC")]
  },
}
json.dump(pro, open(OUT.replace('.kicad_pcb', '.kicad_pro'), 'w'), indent=2)
json.dump(PARTS, open(os.path.join(HERE, 'parts.json'), 'w'), indent=1)
print('saved', OUT, len(PARTS), 'parts', len(NETS), 'nets')
