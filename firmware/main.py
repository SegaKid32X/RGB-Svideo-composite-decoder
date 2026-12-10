# Composite / S-Video -> RGB SCART decoder, rev 2.0 - controller firmware (MicroPython)
#
# Runs on the Raspberry Pi Pico, Pico W, Pico 2, Pico 2 W and pin-compatible 40-pin clones
# (AliExpress purple USB-C RP2040 boards, YD-RP2040 and the like). It only uses machine.Pin,
# machine.I2C and machine.WDT - no chip-specific registers - so the same file works on RP2040 and
# RP2350 boards. Flash the MicroPython UF2 for your board's chip ("Raspberry Pi Pico" build for
# RP2040, "Raspberry Pi Pico 2" build for RP2350), then save this file to the board as  main.py
# (Thonny: File > Save as... > Raspberry Pi Pico > main.py).
#
# Button   short press   switch to the other input and stay there (manual)
#          hold 1.5 s    back to Auto (both LEDs flash twice)
#          hold 5 s      picture-position mode, LEDs blink alternately:
#                          short press = move the picture one step one way,
#                          hold        = move it the other way (repeats while held),
#                          leave it 8 s = save and exit (LEDs flash three times)
# LEDs     solid = that input is selected and has a signal; blinking = selected, no signal yet
#
# The USB serial console (Thonny shell) prints a status line every 2 s while DEBUG = True.
# Ctrl-C stops the loop but the chips keep running, so you can adjust the picture live:
#   pic()                          show the picture settings
#   pic(saturation=150, hue=-6)    change any of them (names as in the settings below)
#   save()                         keep the current ones (picture.json), used at every power-up
#   defaults()                     forget the saved ones, back to the values in this file
#   status(), tvp_w(reg, val), tvp_r(reg), adv_w(reg, val), adv_r(reg)
# Type run() (or press the Pico's reset) to start the loop again.

from machine import Pin, I2C, WDT
import time, json, os

# ------------------------------------------------------------------ settings --
HSYNC_START = 0x76      # TVP5150 reg 0x16, picture position against the sync. 0x80 = TI default;
                        # each step below 0x80 delays the sync by 4 pixel clocks, above 0x80 advances it.
                        # The ADV7391 delays the RGB by ~84 x 27 MHz clocks (~3 us), so the sync
                        # needs ~10 steps of delay. Fine-tune with the button (position mode) or
                        # pic(hpos=...) in the shell.
# Picture controls (TVP5150 decoder, so they work on both inputs). These are the power-up values;
# settings saved with save() or the button (picture.json on the board) take priority.
BRIGHTNESS = 128        # reg 0x09: 0 (dark) .. 255 (bright), 128 = TI default
CONTRAST = 128          # reg 0x0C: 0 .. 207, 128 = TI default. Contrast also moves the black level,
                        # so re-check BRIGHTNESS after changing it
SATURATION = 128        # reg 0x0A: 0 (black and white) .. 255 (about double), 128 = TI default
HUE = 0                 # reg 0x0B: -128 (-180 deg) .. 127 (+180 deg), 0 = TI default. NTSC and PAL;
                        # no effect on SECAM
SHARPNESS = 0           # reg 0x08 peaking gain: 0 (off, TI default), 1 (x0.5), 2 (x1), 3 (x2)
PREFER = 'svideo'       # 'svideo' or 'composite': which one Auto picks when both have a signal
EXTRA_STANDARDS = True  # True: also auto-detect PAL-M, PAL-N and NTSC 4.43 (TI masks these by
                        # default). Set False if an NTSC source ever decodes black-and-white.
DEBUG = True            # status line every 2 s on the USB serial console
USE_WATCHDOG = False    # True once it all works: reboots the board if the loop ever hangs
                        # (with it on, Ctrl-C in Thonny reboots the board 8 s later)

# ------------------------------------------------------------------ pins ------
TVP_ADDR, ADV_ADDR = 0x5C, 0x2A          # 0xB8 / 0x54 in 8-bit notation
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100_000)
tvp_reset = Pin(6, Pin.OUT, value=0)     # R9 pulls it low (reset) until this runs
tvp_pdn = Pin(7, Pin.OUT, value=1)
adv_reset = Pin(8, Pin.OUT, value=0)     # R24 pulls it low (reset) until this runs
vin_sel = Pin(10, Pin.OUT, value=0)      # 0 = composite on AIP1B, 1 = S-Video chroma on AIP1B
csync_pol = Pin(11, Pin.OUT, value=1)
button = Pin(14, Pin.IN, Pin.PULL_UP)    # SW1 and the panel header, active low
led_sv = Pin(16, Pin.OUT, value=0)
led_cv = Pin(17, Pin.OUT, value=0)
tvp_hs = Pin(18, Pin.IN)
tvp_vs = Pin(19, Pin.IN)
Pin(21, Pin.IN, Pin.PULL_UP); Pin(22, Pin.IN, Pin.PULL_UP)   # ADV7391 HSYNC/VSYNC, spare

SVIDEO, COMPOSITE = 1, 0
NAME = {SVIDEO: 'S-Video', COMPOSITE: 'composite'}

# ------------------------------------------------------------------ i2c -------
def tvp_w(reg, val): i2c.writeto_mem(TVP_ADDR, reg, bytes([val]))
def tvp_r(reg): return i2c.readfrom_mem(TVP_ADDR, reg, 1)[0]
def adv_w(reg, val): i2c.writeto_mem(ADV_ADDR, reg, bytes([val]))
def adv_r(reg): return i2c.readfrom_mem(ADV_ADDR, reg, 1)[0]

def log(*a):
    if DEBUG: print(*a)

# ------------------------------------------------------------------ picture settings --
PIC_FILE = 'picture.json'
DEFAULTS = {'hpos': HSYNC_START, 'brightness': BRIGHTNESS, 'contrast': CONTRAST,
            'saturation': SATURATION, 'hue': HUE, 'sharpness': SHARPNESS}
LIMITS = {'hpos': (0x40, 0xC0), 'brightness': (0, 255), 'contrast': (0, 207),
          'saturation': (0, 255), 'hue': (-128, 127), 'sharpness': (0, 3)}
ORDER = ('hpos', 'brightness', 'contrast', 'saturation', 'hue', 'sharpness')

def _clamp(name, v):
    lo, hi = LIMITS[name]
    return max(lo, min(hi, int(v)))

def load_picture():
    cfg = {k: _clamp(k, v) for k, v in DEFAULTS.items()}
    try:
        with open(PIC_FILE) as f:
            saved = json.load(f)
        for k in ORDER:
            if k in saved:
                cfg[k] = _clamp(k, saved[k])
    except (OSError, ValueError, TypeError, AttributeError):
        pass                                     # no file or a damaged one: use the defaults
    return cfg

picture = load_picture()

def apply_picture(names=ORDER):
    for k in names:
        v = picture[k]
        if k == 'hpos':
            tvp_w(0x16, v)                       # HSYNC start
        elif k == 'brightness':
            tvp_w(0x09, v)
        elif k == 'contrast':
            tvp_w(0x0C, v)
        elif k == 'saturation':
            tvp_w(0x0A, v)
        elif k == 'hue':
            tvp_w(0x0B, v & 0xFF)                # two's complement: -128 -> 0x80
        elif k == 'sharpness':
            tvp_w(0x08, (tvp_r(0x08) & 0xF3) | (v << 2))   # peaking gain, bits 3:2

def pic(**changes):
    """Show the picture settings, or change some live: pic(saturation=150, hue=-6)."""
    bad = [k for k in changes if k not in LIMITS]
    if bad:
        print('unknown setting %s; use: %s' % (', '.join(bad), ', '.join(ORDER)))
        return
    for k, v in changes.items():
        picture[k] = _clamp(k, v)
    apply_picture([k for k in ORDER if k in changes])
    print(', '.join(('%s=0x%02X' if k == 'hpos' else '%s=%d') % (k, picture[k]) for k in ORDER))

def save():
    """Keep the current picture settings across power cycles."""
    try:
        with open(PIC_FILE, 'w') as f:
            json.dump(picture, f)
        log('saved', PIC_FILE)
    except OSError as e:
        log('could not save', PIC_FILE, e)

def defaults():
    """Forget the saved settings and go back to the values at the top of this file."""
    try:
        os.remove(PIC_FILE)
    except OSError:
        pass
    picture.update({k: _clamp(k, v) for k, v in DEFAULTS.items()})
    apply_picture()
    pic()

# ------------------------------------------------------------------ decoder ----
cur_input = SVIDEO if PREFER == 'svideo' else COMPOSITE

def tvp_init():
    tvp_pdn.value(1)
    tvp_reset.value(0); time.sleep_ms(25)        # >= 20 ms after the supplies are up
    tvp_reset.value(1); time.sleep_ms(2)         # >= 200 us before I2C
    tvp_w(0x03, 0x0D)        # enable YOUT[7:0], HSYNC/VSYNC outputs and SCLK
    tvp_w(0x0D, 0x07)        # 8-bit 4:2:2 ITU-R BT.656 with embedded syncs, BT.601 code range
    tvp_w(0x04, 0xC0 if EXTRA_STANDARDS else 0xDC)   # autoswitch mask (0xDC = TI default)
    tvp_w(0x28, 0x00)        # video standard = autoswitch
    apply_picture()          # position, brightness, contrast, saturation, hue, sharpness
    select_input(cur_input)

def select_input(which):
    global cur_input
    cur_input = which
    if which == SVIDEO:
        vin_sel.value(1); tvp_w(0x00, 0x01)      # S-Video: Y on AIP1A, C on AIP1B
    else:
        vin_sel.value(0); tvp_w(0x00, 0x02)      # composite on AIP1B

def tvp_locked():
    return (tvp_r(0x88) & 0x06) == 0x06          # horizontal and vertical lock

def tvp_625():
    return (tvp_r(0x8C) & 0x0F) in (0b0011, 0b0111, 0b1011)   # PAL B/D/G/H/I/N, PAL-Nc, SECAM

def wait_lock(ms=400):
    for _ in range(ms // 50):
        time.sleep_ms(50)
        if not button.value():                   # let a button press interrupt the scan
            return False
        if tvp_locked():
            return True
    return False

def scan():
    """Auto mode: try the preferred input, then the other. Returns True if one locked."""
    first = SVIDEO if PREFER == 'svideo' else COMPOSITE
    for which in (first, 1 - first):
        if not button.value():
            return False
        select_input(which)
        if wait_lock():
            return True
    return False

# ------------------------------------------------------------------ encoder ----
adv_625 = None

def adv_init():
    global adv_625
    adv_625 = None
    adv_reset.value(0); time.sleep_ms(2)
    adv_reset.value(1); time.sleep_ms(5)
    adv_w(0x17, 0x02)        # software reset
    time.sleep_ms(2)
    adv_w(0x00, 0x1C)        # DACs 1-3 on, PLL on (16x oversampling)
    adv_w(0x01, 0x00)        # SD input mode: 8-bit BT.656, slave to the EAV/SAV codes
    adv_standard(False)
    adv_w(0x82, 0xC1)        # component out (not CVBS/Y-C), no pedestal, PrPb SSAF on
    r = adv_r(0x02)
    adv_w(0x02, r & ~0x30)   # RGB (not YPrPb), no sync on the RGB outputs

def adv_standard(is625):
    global adv_625
    if is625 != adv_625:
        adv_w(0x80, 0x11 if is625 else 0x10)     # PAL B/D/G/H/I or NTSC; SSAF luma, 1.3 MHz chroma
        adv_625 = is625
        log('encoder set to', '625 lines (PAL/SECAM)' if is625 else '525 lines (NTSC)')

# ------------------------------------------------------------------ csync ------
def set_csync_polarity():
    """Pick CSYNC_POL so the XOR'd csync idles high (negative-going sync, as SCART expects)."""
    hs = vs = 0
    for _ in range(2000):
        hs += tvp_hs.value(); vs += tvp_vs.value()
    idle = int(hs > 1000) ^ int(vs > 1000)       # XOR output level between sync pulses
    csync_pol.value(1 ^ idle)                    # CSYNC = HS ^ VS ^ POL -> idle high

# ------------------------------------------------------------------ button -----
_b_t0 = None     # press start time, None when released
_b_stage = 0     # 0 = under 1.5 s, 1 = past 1.5 s, 2 = past 5 s, 3 = swallow until release
_b_next = 0

def poll_button(now):
    """Returns 'short' (released before 1.5 s), 'long' (reached 1.5 s), 'longer' (reached 5 s),
    'repeat' (every 0.3 s while held past 1.5 s) or None."""
    global _b_t0, _b_stage, _b_next
    if not button.value():
        if _b_t0 is None:
            _b_t0, _b_stage = now, 0
            return None
        held = time.ticks_diff(now, _b_t0)
        if _b_stage == 0 and held >= 1500:
            _b_stage, _b_next = 1, time.ticks_add(now, 300)
            return 'long'
        if _b_stage == 1 and held >= 5000:
            _b_stage = 2
            return 'longer'
        if _b_stage in (1, 2) and time.ticks_diff(now, _b_next) >= 0:
            _b_next = time.ticks_add(now, 300)
            return 'repeat'
        return None
    if _b_t0 is not None:
        held, stage = time.ticks_diff(now, _b_t0), _b_stage
        _b_t0 = None
        if stage == 0 and held >= 30:
            return 'short'
    return None

def swallow_press():
    global _b_stage
    if _b_t0 is not None:
        _b_stage = 3

# ------------------------------------------------------------------ main -------
mode = 'auto'            # 'auto', 'manual' or 'position'

def status():
    try:
        s88, s8c = tvp_r(0x88), tvp_r(0x8C)
    except OSError:
        s88 = s8c = None
    if s88 is None:
        print('mode', mode, '| decoder not answering on I2C')
        return
    print('mode', mode, '| input', NAME[cur_input], '| tvp88 %02X 8C %02X' % (s88, s8c),
          '| locked', (s88 & 0x06) == 0x06, '| %s lines' % (625 if adv_625 else 525),
          '| csync_pol', csync_pol.value(), '| hpos 0x%02X' % picture['hpos'])

def flash_both(times=2):
    for _ in range(times):
        led_sv.value(1); led_cv.value(1); time.sleep_ms(120)
        led_sv.value(0); led_cv.value(0); time.sleep_ms(120)

def init_chips():
    try:
        tvp_init(); adv_init()
        log('TVP5150 id %02X%02X, ADV7391 answering' % (tvp_r(0x80), tvp_r(0x81)))
        return True
    except OSError as e:
        try:
            found = ', '.join('0x%02X' % a for a in i2c.scan()) or 'nothing'
        except OSError:
            found = 'scan failed'
        log('I2C error during init:', e, '| answering:', found, '(want 0x5C TVP5150 and 0x2A ADV7391)')
        return False

def run():
    global mode
    wdt = WDT(timeout=8000) if USE_WATCHDOG else None
    hw_ok = init_chips()
    was_locked = False
    std_votes = 0
    next_scan = next_log = next_retry = 0
    pos_last = 0
    prev_mode = 'auto'
    while True:
        if wdt: wdt.feed()
        now = time.ticks_ms()

        # --- button
        ev = poll_button(now)
        if mode == 'position':
            if ev in ('short', 'long', 'repeat') and hw_ok:
                try:
                    picture['hpos'] = _clamp('hpos', picture['hpos'] + (1 if ev == 'short' else -1))
                    apply_picture(('hpos',))
                except OSError:
                    hw_ok = False
                log('picture position 0x%02X' % picture['hpos'])
                pos_last = now
            elif _b_t0 is None and time.ticks_diff(now, pos_last) > 8000:
                save(); flash_both(3)
                mode = prev_mode; next_scan = 0
        elif ev == 'short' and hw_ok:
            mode = 'manual'
            try:
                select_input(1 - cur_input); was_locked = False
            except OSError:
                hw_ok = False
            log('manual:', NAME[cur_input])
        elif ev == 'long':
            mode = 'auto'; next_scan = 0
            flash_both(); log('auto mode')
        elif ev == 'longer':
            prev_mode, mode, pos_last = 'auto', 'position', now
            swallow_press(); log('picture-position mode, now 0x%02X' % picture['hpos'])

        # --- chips: re-init if they stopped answering
        if not hw_ok and time.ticks_diff(now, next_retry) >= 0:
            next_retry = time.ticks_add(now, 5000)
            hw_ok = init_chips()
            was_locked = False

        # --- lock tracking, Auto scan, NTSC/PAL, csync polarity
        locked = False
        if hw_ok:
            try:
                locked = tvp_locked()
                if (not locked and mode == 'auto' and _b_t0 is None
                        and time.ticks_diff(now, next_scan) >= 0):
                    locked = scan()
                    next_scan = time.ticks_add(time.ticks_ms(), 1000)
                if locked:
                    want = tvp_625()
                    if want == adv_625:
                        std_votes = 0
                    else:
                        std_votes += 1
                        if std_votes >= 3 or adv_625 is None:   # 3 reads in a row before switching
                            adv_standard(want); std_votes = 0
                    if not was_locked:
                        time.sleep_ms(100); set_csync_polarity()
                        log('locked:', NAME[cur_input])
            except OSError as e:
                log('I2C error:', e); hw_ok = False
        was_locked = locked

        # --- LEDs
        blink = (now // 250) & 1
        if mode == 'position':
            led_sv.value(blink); led_cv.value(1 - blink)
        else:
            on = 1 if locked else blink
            led_sv.value(on if cur_input == SVIDEO else 0)
            led_cv.value(on if cur_input == COMPOSITE else 0)

        if DEBUG and time.ticks_diff(now, next_log) >= 0:
            status(); next_log = time.ticks_add(now, 2000)
        time.sleep_ms(20)

if __name__ == '__main__':
    run()
