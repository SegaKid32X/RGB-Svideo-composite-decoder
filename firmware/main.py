# A2M6014 (AppleColor RGB) composite / S-Video board - controller firmware
# MicroPython for the Raspberry Pi Pico. Copy this file to the Pico as  main.py
# (Thonny: open it, File > Save as... > Raspberry Pi Pico > main.py).
#
# What it does
#   * brings up the TVP5150AM1 decoder and the ADV7391 encoder over I2C
#   * picks composite or S-Video automatically (S-Video wins if both are live)
#   * watches the IIgs composite sync and the decoder lock and drives the
#     SN74CBT3257 source switch:  switch up = IIgs, down = Video, centre = Auto
#   * makes the decoded picture's composite sync match the IIgs sync polarity
#
# Serial console (Thonny shell) prints a status line every 2 s while DEBUG = True.
# Ctrl-C stops the loop; you can then call tvp_w(), adv_w(), status() by hand.

from machine import Pin, I2C, mem32, WDT
import time, rp2

# ------------------------------------------------------------------ settings --
HSYNC_START = 0x8A      # TVP5150 reg 0x16, 0x80 = no shift, 1 step = 4 pixel clocks.
                        # Moves the decoded picture left/right against the sync.
                        # The ADV7391 adds ~3 us of pipeline delay, which this
                        # compensates. Tune by +/-1 until it lines up with the IIgs.
CSYNC_MODE = 'xor'      # 'xor' = gates U9/U10 (JP1 1-2, as shipped)
                        # 'pio' = Pico makes an AND-type csync on GP20 (cut JP1 1-2, bridge 2-3)
CSYNC_NEGATIVE = None   # None = learn from the IIgs sync (default negative); True/False forces it
AUTO_POLICY = 'last'    # 'last': the source that came on most recently wins
                        # 'iigs': IIgs whenever its sync is present
DEBUG = True            # status line every 2 s on the USB serial console
USE_WATCHDOG = False    # set True once tuned: resets the Pico if the loop ever hangs
                        # (with it on, Ctrl-C in Thonny reboots the Pico 8 s later)

# ------------------------------------------------------------------ pins ------
TVP_ADDR, ADV_ADDR = 0x5C, 0x2A          # 0xB8 / 0x54 in 8-bit notation
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100_000)
tvp_reset = Pin(6, Pin.OUT, value=0)
tvp_pdn = Pin(7, Pin.OUT, value=1)
adv_reset = Pin(8, Pin.OUT, value=0)
src_sel = Pin(9, Pin.OUT, value=0)       # 0 = IIgs, 1 = decoder
vin_sel = Pin(10, Pin.OUT, value=0)      # 0 = composite on AIP1B, 1 = S-Video chroma on AIP1B
csync_pol = Pin(11, Pin.OUT, value=1)
sw_iigs = Pin(14, Pin.IN, Pin.PULL_UP)
sw_vid = Pin(15, Pin.IN, Pin.PULL_UP)
led_iigs = Pin(16, Pin.OUT, value=0)
led_vid = Pin(17, Pin.OUT, value=0)
tvp_hs = Pin(18, Pin.IN)
tvp_vs = Pin(19, Pin.IN)
Pin(20, Pin.IN)                          # CSYNC_PIO stays high-Z unless CSYNC_MODE = 'pio'
Pin(21, Pin.IN); Pin(22, Pin.IN)         # ADV7391 HSYNC/VSYNC (spare)

IIGS, VIDEO = 0, 1

# ------------------------------------------------------------------ i2c -------
def tvp_w(reg, val): i2c.writeto_mem(TVP_ADDR, reg, bytes([val]))
def tvp_r(reg): return i2c.readfrom_mem(TVP_ADDR, reg, 1)[0]
def adv_w(reg, val): i2c.writeto_mem(ADV_ADDR, reg, bytes([val]))
def adv_r(reg): return i2c.readfrom_mem(ADV_ADDR, reg, 1)[0]

def log(*a):
    if DEBUG: print(*a)

# ------------------------------------------------------------------ IIgs sync detect --
# GP13 (IIGS_DET) is PWM slice 6 channel B. In "count rising edges of B" mode the
# slice counter becomes a hardware edge counter, so 15.7 kHz costs no CPU time.
_RESETS = 0x4000C000
_PWM6 = 0x40050000 + 6 * 0x14
_GPIO13_CTRL = 0x40014000 + 13 * 8 + 4
_SIO_IN = 0xD0000004

def edge_counter_init():
    Pin(13, Pin.IN)                              # pad: input enabled
    mem32[_RESETS + 0x3000] = 1 << 14            # take the PWM block out of reset
    while not mem32[_RESETS + 8] & (1 << 14): pass
    mem32[_GPIO13_CTRL] = 4                      # FUNCSEL = PWM
    mem32[_PWM6 + 0x00] = 0                      # CSR off while configuring
    mem32[_PWM6 + 0x04] = 1 << 4                 # DIV = 1.0
    mem32[_PWM6 + 0x10] = 0xFFFF                 # TOP
    mem32[_PWM6 + 0x08] = 0                      # CTR
    mem32[_PWM6 + 0x00] = (2 << 4) | 1           # DIVMODE = rising edges of B, EN

def iigs_edges(ms=50):
    mem32[_PWM6 + 0x08] = 0
    time.sleep_ms(ms)
    return mem32[_PWM6 + 0x08] & 0xFFFF

def iigs_present():
    n = iigs_edges(50)                           # 15.7 kHz -> ~787 edges in 50 ms
    return 500 < n < 1250, n

def iigs_negative():
    """True if the IIgs sync idles high (negative-going pulses)."""
    hi = 0
    for _ in range(4000):
        hi += (mem32[_SIO_IN] >> 13) & 1
    return hi > 2000

# ------------------------------------------------------------------ decoder ----
SVIDEO, COMPOSITE = 1, 0
cur_input = None

def tvp_init():
    tvp_pdn.value(1)
    tvp_reset.value(0); time.sleep_ms(25)        # >= 20 ms after supplies are up
    tvp_reset.value(1); time.sleep_ms(2)         # >= 200 us before I2C
    tvp_w(0x03, 0x0D)        # enable YOUT[7:0], sync outputs and SCLK
    tvp_w(0x0D, 0x07)        # 8-bit 4:2:2 ITU-R BT.656, embedded syncs, BT.601 code range
    tvp_w(0x04, 0xC0)        # unmask all standards for autoswitch
    tvp_w(0x28, 0x00)        # standard = autoswitch
    tvp_w(0x16, HSYNC_START) # HSYNC position (compensates the encoder pipeline)
    select_input(SVIDEO)

def select_input(which):
    global cur_input
    cur_input = which
    if which == SVIDEO:
        vin_sel.value(1); tvp_w(0x00, 0x01)      # AIP1A = Y, AIP1B = C
    else:
        vin_sel.value(0); tvp_w(0x00, 0x02)      # composite on AIP1B

def tvp_locked():
    s = tvp_r(0x88)
    return (s & 0x06) == 0x06                    # H and V lock

def tvp_625():
    std = tvp_r(0x8C) & 0x0F
    return std in (0b0011, 0b0111, 0b1011)       # PAL B/G/H/I/N, PAL Nc, SECAM -> 625 lines

def find_input():
    """Try S-Video, then composite. Returns True if something locked."""
    for which in (SVIDEO, COMPOSITE):
        select_input(which)
        for _ in range(8):                       # up to ~400 ms to lock
            time.sleep_ms(50)
            if tvp_locked():
                return True
    return False

# ------------------------------------------------------------------ encoder ----
adv_625 = None

def adv_init():
    adv_reset.value(1); time.sleep_ms(5)
    adv_w(0x17, 0x02)        # software reset
    time.sleep_ms(2)
    adv_w(0x00, 0x1C)        # DACs 1-3 on, PLL on
    adv_w(0x01, 0x00)        # SD input mode (8-bit BT.656, slave to EAV/SAV)
    adv_standard(False)
    adv_w(0x82, 0xC1)        # component (RGB) out, no pedestal, PrPb SSAF on
    r = adv_r(0x02)
    adv_w(0x02, r & ~0x30)   # RGB (not YPrPb), no sync on RGB

def adv_standard(is625):
    global adv_625
    if is625 != adv_625:
        adv_w(0x80, 0x11 if is625 else 0x10)     # PAL B/D/G/H/I or NTSC; SSAF luma, 1.3 MHz chroma
        adv_625 = is625

# ------------------------------------------------------------------ csync ------
want_negative = True

def set_csync_polarity():
    """XOR mode: choose CSYNC_POL so the decoded csync idles at the wanted level."""
    if CSYNC_MODE != 'xor':
        return
    hs = vs = 0
    for _ in range(2000):
        hs += tvp_hs.value(); vs += tvp_vs.value()
    hs_idle, vs_idle = int(hs > 1000), int(vs > 1000)
    idle_xor = hs_idle ^ vs_idle
    # CSYNC_XOR idle = idle_xor ^ POL; negative sync wants it to idle high
    csync_pol.value((1 ^ idle_xor) if want_negative else idle_xor)

@rp2.asm_pio(set_init=rp2.PIO.OUT_HIGH, out_init=rp2.PIO.OUT_HIGH)
def csync_and():
    wrap_target()
    label("top")
    jmp(pin, "follow")      # VS inactive (high after normalising) -> follow HS
    set(pins, 0)            # VS active -> sync active
    jmp("top")
    label("follow")
    mov(pins, pins)         # copy HS (in_base) to the output
    wrap()

_sm = None
def pio_csync_start():
    """AND-type csync on GP20: inputs normalised to active-low, output inverted if positive."""
    global _sm
    for gp in (18, 19):                                     # sample the raw pins first
        a = 0x40014000 + gp * 8 + 4
        mem32[a] = mem32[a] & ~(3 << 16)
    hs = sum(tvp_hs.value() for _ in range(2000)) > 1000   # idles high -> active low
    vs = sum(tvp_vs.value() for _ in range(2000)) > 1000
    for gp, idle_high in ((18, hs), (19, vs)):
        a = 0x40014000 + gp * 8 + 4
        mem32[a] = (mem32[a] & ~(3 << 16)) | ((0 if idle_high else 1) << 16)   # INOVER
    if _sm is None:
        _sm = rp2.StateMachine(0, csync_and, freq=125_000_000, in_base=Pin(18),
                               out_base=Pin(20), set_base=Pin(20), jmp_pin=Pin(19))
        _sm.active(1)
    a = 0x40014000 + 20 * 8 + 4
    mem32[a] = (mem32[a] & ~(3 << 8)) | ((0 if want_negative else 1) << 8)       # OUTOVER

def apply_csync():
    if CSYNC_MODE == 'xor':
        set_csync_polarity()
    else:
        pio_csync_start()

# ------------------------------------------------------------------ main -------
def switch_mode():
    if not sw_iigs.value(): return 'iigs'
    if not sw_vid.value(): return 'video'
    return 'auto'

def status():
    try:
        s88, s8c = tvp_r(0x88), tvp_r(0x8C)
    except OSError:
        s88 = s8c = -1
    n = iigs_edges(50)
    print('switch', switch_mode(), '| src', 'VIDEO' if src_sel.value() else 'IIgs',
          '| input', 'S-Video' if cur_input == SVIDEO else 'composite',
          '| tvp88 %02X 8C %02X' % (s88 & 0xFF, s8c & 0xFF), '| iigs edges/50ms', n,
          '| csync_pol', csync_pol.value())

def run():
    global want_negative
    wdt = WDT(timeout=8000) if USE_WATCHDOG else None
    edge_counter_init()
    hw_ok = False
    try:
        tvp_init(); adv_init(); hw_ok = True
        log('TVP5150 id %02X%02X  ADV7391 ok' % (tvp_r(0x80), tvp_r(0x81)))
    except OSError as e:
        log('I2C error during init:', e, '- check U6/U7 soldering, 3V3_D/1V8 rails')

    if CSYNC_NEGATIVE is not None:
        want_negative = CSYNC_NEGATIVE

    source = IIGS
    last = IIGS
    iigs_prev = vid_prev = False
    iigs_cnt = vid_cnt = 0          # debounce counters
    next_scan = next_log = next_retry = 0
    blink = False
    while True:
        if wdt: wdt.feed()
        now = time.ticks_ms()

        # --- IIgs presence (debounced) and polarity learning
        p, _ = iigs_present()
        iigs_cnt = min(iigs_cnt + 1, 3) if p else max(iigs_cnt - 1, 0)
        iigs_on = iigs_cnt >= 2 if not iigs_prev else iigs_cnt > 0
        if iigs_on and not iigs_prev and CSYNC_NEGATIVE is None:
            neg = iigs_negative()
            if neg != want_negative:
                want_negative = neg
                if hw_ok and vid_prev:
                    apply_csync()

        # --- decoder lock, input search, standard tracking
        if not hw_ok and time.ticks_diff(now, next_retry) >= 0:
            next_retry = time.ticks_add(now, 5000)
            try:
                tvp_init(); adv_init(); hw_ok = True; log('re-init ok')
            except OSError as e:
                log('re-init failed:', e)
        locked = False
        if hw_ok:
            try:
                locked = tvp_locked()
                if not locked and time.ticks_diff(now, next_scan) >= 0:
                    locked = find_input()
                    next_scan = time.ticks_add(time.ticks_ms(), 1000)
                if locked:
                    adv_standard(tvp_625())
            except OSError as e:
                log('I2C error:', e); hw_ok = False
        vid_cnt = min(vid_cnt + 1, 3) if locked else max(vid_cnt - 1, 0)
        vid_on = vid_cnt >= 2 if not vid_prev else vid_cnt > 0
        if vid_on and not vid_prev:
            time.sleep_ms(100)
            apply_csync()

        # --- source decision
        if vid_on and not vid_prev: last = VIDEO
        if iigs_on and not iigs_prev: last = IIGS      # checked second: IIgs wins a tie
        mode = switch_mode()
        if mode == 'iigs':
            source = IIGS
        elif mode == 'video':
            source = VIDEO
        elif AUTO_POLICY == 'iigs':
            source = IIGS if iigs_on or not vid_on else VIDEO
        else:
            if iigs_on and vid_on: source = last
            elif vid_on: source = VIDEO
            else: source = IIGS
        src_sel.value(source)
        iigs_prev, vid_prev = iigs_on, vid_on

        # --- LEDs: lit = selected; blinking = selected but no signal on it
        blink = not blink
        have = iigs_on if source == IIGS else vid_on
        on = 1 if have else int(blink)
        led_iigs.value(on if source == IIGS else 0)
        led_vid.value(on if source == VIDEO else 0)

        if DEBUG and time.ticks_diff(now, next_log) >= 0:
            status(); next_log = time.ticks_add(now, 2000)
        time.sleep_ms(100)

if __name__ == '__main__':
    run()
