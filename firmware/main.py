# Composite / S-Video -> RGB SCART decoder, rev 2.1 - controller firmware (MicroPython)
#
# Runs on the Raspberry Pi Pico, Pico W, Pico 2, Pico 2 W and pin-compatible 40-pin clones
# (AliExpress purple USB-C RP2040 boards, YD-RP2040 and the like). It only uses machine.Pin,
# machine.I2C, machine.WDT and framebuf - no chip-specific registers - so the same file works on
# RP2040 and RP2350 boards. Flash the MicroPython UF2 for your board's chip ("Raspberry Pi Pico"
# build for RP2040, "Raspberry Pi Pico 2" build for RP2350), then save this file to the board as
# main.py (Thonny: File > Save as... > Raspberry Pi Pico > main.py).
#
# Buttons (on the board, and the same on the J7 panel header)
#   MENU  short press   switch to the other input and stay there (manual)
#         hold 1.5 s    back to Auto (LEDs flash twice)
#         hold 5 s      picture-position mode, for one-button setups: short press = one step one way,
#                       hold = the other way; leave it 8 s and it saves
#   UP / DOWN           open the picture menu: saturation, hue, brightness, contrast, sharpness,
#                       position. UP/DOWN change the value (hold to repeat), MENU moves to the next
#                       item, UP+DOWN together puts the item back to its default. Hold MENU 1.5 s or
#                       leave it alone 10 s to save and close.
# LEDs  solid = that input is selected and has a signal; blinking = selected, no signal yet;
#       alternating = menu or position mode. Without an OLED, each MENU press in the menu blinks
#       the S-Video LED once per item number (1 saturation ... 6 position).
# OLED  optional 128x64 or 128x32 I2C module (SSD1306, or SH1106 on most 1.3" ones) on J10 or the
#       panel header. It shows the menu, and the input and video standard for OLED_TIMEOUT seconds
#       after anything changes, then switches off so it doesn't burn in.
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
import time, json, os, framebuf

# ------------------------------------------------------------------ settings --
HSYNC_START = 0x76      # TVP5150 reg 0x16, picture position against the sync. 0x80 = TI default;
                        # each step below 0x80 delays the sync by 4 pixel clocks, above 0x80 advances it.
                        # The ADV7391 delays the RGB by ~84 x 27 MHz clocks (~3 us), so the sync
                        # needs ~10 steps of delay. Fine-tune in the menu ("Position") or with
                        # pic(hpos=...) in the shell.
# Picture controls (TVP5150 decoder, so they work on both inputs). These are the power-up values;
# settings saved from the menu or with save() (picture.json on the board) take priority.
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
OLED_TYPE = 'ssd1306'   # 'ssd1306' (most 0.96" and 0.91" modules) or 'sh1106' (most 1.3" modules)
OLED_HEIGHT = 64        # 64 for 0.96" and 1.3" modules, 32 for 0.91" ones
OLED_FLIP = False       # True turns the display upside down (module mounted the other way up)
OLED_TIMEOUT = 10       # seconds the status screen stays on after a change; 0 = always on (burns in)
DEBUG = True            # status line every 2 s on the USB serial console
USE_WATCHDOG = False    # True once it all works: reboots the board if the loop ever hangs
                        # (with it on, Ctrl-C in Thonny reboots the board 8 s later)

# ------------------------------------------------------------------ pins ------
TVP_ADDR, ADV_ADDR = 0x5C, 0x2A          # 0xB8 / 0x54 in 8-bit notation
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100_000)          # video chips
i2c_p = I2C(1, sda=Pin(26), scl=Pin(27), freq=400_000)      # panel bus (OLED), kept separate
tvp_reset = Pin(6, Pin.OUT, value=0)     # R9 pulls it low (reset) until this runs
tvp_pdn = Pin(7, Pin.OUT, value=1)
adv_reset = Pin(8, Pin.OUT, value=0)     # R24 pulls it low (reset) until this runs
vin_sel = Pin(10, Pin.OUT, value=0)      # 0 = composite on AIP1B, 1 = S-Video chroma on AIP1B
csync_pol = Pin(11, Pin.OUT, value=1)
button = Pin(14, Pin.IN, Pin.PULL_UP)    # MENU: SW1 and panel pin 5, active low
up_pin = Pin(20, Pin.IN, Pin.PULL_UP)    # UP: SW2 and panel pin 6
down_pin = Pin(28, Pin.IN, Pin.PULL_UP)  # DOWN: SW3 and panel pin 7
led_sv = Pin(16, Pin.OUT, value=0)
led_cv = Pin(17, Pin.OUT, value=0)
tvp_hs = Pin(18, Pin.IN)
tvp_vs = Pin(19, Pin.IN)
Pin(21, Pin.IN, Pin.PULL_UP); Pin(22, Pin.IN, Pin.PULL_UP)   # ADV7391 HSYNC/VSYNC, spare

SVIDEO, COMPOSITE = 1, 0
NAME = {SVIDEO: 'S-Video', COMPOSITE: 'composite'}

def any_button():
    return not (button.value() and up_pin.value() and down_pin.value())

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
MENU = ('saturation', 'hue', 'brightness', 'contrast', 'sharpness', 'hpos')   # menu order
LABEL = {'saturation': 'Saturation', 'hue': 'Hue', 'brightness': 'Brightness', 'contrast': 'Contrast',
         'sharpness': 'Sharpness', 'hpos': 'Position'}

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

def step_setting(k, d):
    """Move one setting by d (menu units) and apply it. Position counts up as the sync delay grows."""
    old = picture[k]
    picture[k] = _clamp(k, old - d if k == 'hpos' else old + d)
    if picture[k] != old:
        apply_picture((k,))
    return picture[k] != old

# ------------------------------------------------------------------ decoder ----
cur_input = SVIDEO if PREFER == 'svideo' else COMPOSITE
STD_NAME = {0b0001: 'NTSC', 0b0011: 'PAL', 0b0101: 'PAL-M', 0b0111: 'PAL-N', 0b1001: 'NTSC 4.43',
            0b1011: 'SECAM'}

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

def tvp_std():
    return tvp_r(0x8C) & 0x0F                    # see STD_NAME

def is625(std):
    return std in (0b0011, 0b0111, 0b1011)       # PAL B/D/G/H/I/N, PAL-Nc, SECAM

def wait_lock(ms=400):
    for _ in range(ms // 50):
        time.sleep_ms(50)
        if any_button():                         # let a button press interrupt the scan
            return False
        if tvp_locked():
            return True
    return False

def scan():
    """Auto mode: try the preferred input, then the other. Returns True if one locked."""
    first = SVIDEO if PREFER == 'svideo' else COMPOSITE
    for which in (first, 1 - first):
        if any_button():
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

def adv_standard(lines625):
    global adv_625
    if lines625 != adv_625:
        adv_w(0x80, 0x11 if lines625 else 0x10)  # PAL B/D/G/H/I or NTSC; SSAF luma, 1.3 MHz chroma
        adv_625 = lines625
        log('encoder set to', '625 lines (PAL/SECAM)' if lines625 else '525 lines (NTSC)')

# ------------------------------------------------------------------ csync ------
def set_csync_polarity():
    """Pick CSYNC_POL so the XOR'd csync idles high (negative-going sync, as SCART expects)."""
    hs = vs = 0
    for _ in range(2000):
        hs += tvp_hs.value(); vs += tvp_vs.value()
    idle = int(hs > 1000) ^ int(vs > 1000)       # XOR output level between sync pulses
    csync_pol.value(1 ^ idle)                    # CSYNC = HS ^ VS ^ POL -> idle high

# ------------------------------------------------------------------ buttons ----
class Button:
    """Active-low button, debounced over two polls. poll() returns a list of events:
    'press' (pressed), 'short' (released before 1.5 s), 'long' (held 1.5 s), 'longer' (held 5 s),
    'repeat' (while held: fast=True from 0.4 s, every 120 ms, every 40 ms after 2 s;
    fast=False every 0.3 s once past 1.5 s)."""
    def __init__(self, pin, fast):
        self.pin, self.fast = pin, fast
        self.down = self._cand = False
        self._n = self.stage = 0
        self.t0 = self._next = 0
    def poll(self, now):
        raw = not self.pin.value()
        if raw == self._cand:
            self._n += 1
        else:
            self._cand, self._n = raw, 1
        ev = []
        if self._n >= 2 and raw != self.down:            # debounced edge
            self.down = raw
            if raw:
                self.t0, self.stage = now, 0
                self._next = time.ticks_add(now, 400 if self.fast else 1800)
                ev.append('press')
            elif self.stage == 0:
                ev.append('short')
            return ev
        if self.down and self.stage != 9:
            held = time.ticks_diff(now, self.t0)
            if self.stage == 0 and held >= 1500:
                self.stage = 1; ev.append('long')
            elif self.stage == 1 and held >= 5000:
                self.stage = 2; ev.append('longer')
            if time.ticks_diff(now, self._next) >= 0:
                if self.fast:
                    self._next = time.ticks_add(now, 40 if held >= 2000 else 120)
                    ev.append('repeat')
                elif self.stage:
                    self._next = time.ticks_add(now, 300)
                    ev.append('repeat')
        return ev
    def held(self, now):
        return time.ticks_diff(now, self.t0) if self.down else 0
    def swallow(self):
        """No more events from this press."""
        if self.down:
            self.stage = 9

b_menu, b_up, b_down = Button(button, False), Button(up_pin, True), Button(down_pin, True)

# ------------------------------------------------------------------ OLED -------
class OLED:
    """SSD1306 / SH1106 over I2C, page addressing (works on both), framebuf for drawing."""
    def __init__(self, bus, addr):
        self.bus, self.addr = bus, addr
        self.w, self.h = 128, (32 if OLED_HEIGHT == 32 else 64)
        self.pages = self.h // 8
        self.buf = bytearray(self.w * self.pages)
        self.mv = memoryview(self.buf)
        self.fb = framebuf.FrameBuffer(self.buf, self.w, self.h, framebuf.MONO_VLSB)
        self.col = 2 if OLED_TYPE == 'sh1106' else 0     # SH1106 RAM is 132 wide, centred
        self.on = False
        seg, com = (0xA0, 0xC0) if OLED_FLIP else (0xA1, 0xC8)
        if OLED_TYPE == 'sh1106':
            seq = (0xAE, 0xD5, 0x80, 0xA8, self.h - 1, 0xD3, 0x00, 0x40, 0xAD, 0x8B, seg, com,
                   0xDA, 0x12, 0x81, 0x80, 0xD9, 0x22, 0xDB, 0x35, 0xA4, 0xA6)
        else:
            seq = (0xAE, 0x20, 0x02, 0xD5, 0x80, 0xA8, self.h - 1, 0xD3, 0x00, 0x40, 0x8D, 0x14,
                   seg, com, 0xDA, 0x12 if self.h == 64 else 0x02, 0x81, 0x80, 0xD9, 0xF1,
                   0xDB, 0x30, 0xA4, 0xA6)
        self.cmd(*seq)
        self.fb.fill(0)
        self.show()
    def cmd(self, *c):
        self.bus.writeto(self.addr, bytes((0x00,) + c))
    def show(self):
        for p in range(self.pages):
            self.cmd(0xB0 | p, self.col & 0x0F, 0x10 | (self.col >> 4))
            self.bus.writevto(self.addr, (b'\x40', self.mv[p * self.w:(p + 1) * self.w]))
    def power(self, on):
        if on != self.on:
            self.cmd(0xAF if on else 0xAE)
            self.on = on

oled = None

def oled_find():
    """Look for a module at 0x3C / 0x3D on the panel bus; returns True if one is ready."""
    global oled
    if oled:
        return True
    try:
        found = [a for a in i2c_p.scan() if a in (0x3C, 0x3D)]
        if found:
            oled = OLED(i2c_p, found[0])
            log('OLED at 0x%02X (%s, 128x%d)' % (found[0], OLED_TYPE, oled.h))
    except OSError as e:
        log('OLED init failed:', e)
        oled = None
    return oled is not None

def oled_do(fn, *a):
    """Run a display function; if the module stops answering, carry on without it."""
    global oled
    if oled:
        try:
            fn(*a)
        except OSError:
            log('OLED stopped answering')
            oled = None

def _signed(v):
    return '+%d' % v if v > 0 else '%d' % v

def shown(k, v):
    if k == 'hpos':
        return _signed(0x80 - v)                 # sync delay in steps; TI default = 0
    if k == 'hue':
        return '%s (%s deg)' % (_signed(v), _signed(round(v * 180 / 128)))
    if k == 'sharpness':
        return ('off', 'low', 'medium', 'high')[v]
    return '%d' % v

def _bar(fb, y, k):
    lo, hi = LIMITS[k]
    v = picture[k]
    frac = (hi - v) / (hi - lo) if k == 'hpos' else (v - lo) / (hi - lo)
    fb.rect(0, y, 128, 8, 1)
    fb.fill_rect(2, y + 2, int(124 * frac + 0.5), 4, 1)
    if k in ('hue', 'hpos'):
        fb.vline(64, y - 2, 12, 1)               # centre mark

def draw_menu(k, hint):
    fb = oled.fb
    fb.fill(0)
    fb.text(LABEL[k], 0, 0)
    n = '%d/%d' % (MENU.index(k) + 1, len(MENU))
    fb.text(n, 128 - 8 * len(n), 0)
    if oled.h == 64:
        fb.text(shown(k, picture[k]), 0, 16)
        dv = _clamp(k, DEFAULTS[k])
        fb.text('default ' + (_signed(dv) if k == 'hue' else shown(k, dv)), 0, 28)
        _bar(fb, 42, k)
        fb.text(hint, 0, 56)
    else:
        fb.text(shown(k, picture[k]), 0, 11)
        _bar(fb, 23, k)
    oled.show()

def draw_status(locked, std):
    fb = oled.fb
    fb.fill(0)
    fb.text('S-VIDEO' if cur_input == SVIDEO else 'VIDEO', 0, 0)
    m = 'AUTO' if mode == 'auto' else 'MANUAL'
    fb.text(m, 128 - 8 * len(m), 0)
    what = STD_NAME.get(std, 'locked') if locked else 'no signal'
    if oled.h == 64:
        fb.hline(0, 11, 128, 1)
        fb.text(what, 0, 20)
        if locked:
            fb.text('%d lines' % (625 if adv_625 else 525), 0, 32)
        fb.text('UP/DOWN: picture', 0, 56)
    else:
        fb.text(what, 0, 12)
        fb.text('UP/DOWN: picture', 0, 24)
    oled.show()

def draw_text(*lines):
    fb = oled.fb
    fb.fill(0)
    for i, s in enumerate(lines):
        fb.text(s, 0, (24 if oled.h == 64 else 8) + 12 * i)
    oled.show()

# ------------------------------------------------------------------ main -------
mode = 'auto'            # input selection: 'auto' or 'manual'
ui = 'normal'            # 'normal', 'menu' or 'position'
menu_item = 0

def status():
    try:
        s88, s8c = tvp_r(0x88), tvp_r(0x8C)
    except OSError:
        s88 = s8c = None
    if s88 is None:
        print('mode', mode, ui, '| decoder not answering on I2C')
        return
    print('mode', mode, ui, '| input', NAME[cur_input], '| tvp88 %02X 8C %02X' % (s88, s8c),
          '| locked', (s88 & 0x06) == 0x06, '| %s lines' % (625 if adv_625 else 525),
          '| csync_pol', csync_pol.value(), '| hpos 0x%02X' % picture['hpos'],
          '| OLED', 'yes' if oled else 'no')

led_pattern = None       # (start, count, both): LED flashes shown without stopping the loop

def flash(count, both=True):
    """Flash both LEDs (or the S-Video LED alone) count times, in the background."""
    global led_pattern
    led_pattern = (time.ticks_ms(), count, both)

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
    global mode, ui, menu_item, led_pattern
    wdt = WDT(timeout=8000) if USE_WATCHDOG else None
    hw_ok = init_chips()
    oled_find()
    was_locked = False
    std = 0
    std_votes = 0
    changed = False                              # settings changed since the menu opened
    both_done = False
    next_scan = next_log = next_retry = 0
    ui_last = 0                                  # last button activity in menu / position mode
    redraw = True
    wake_until = time.ticks_add(time.ticks_ms(), OLED_TIMEOUT * 1000)
    msg, msg_until = None, 0

    def leave(now):                              # close the menu / position mode
        global ui
        nonlocal changed, redraw, wake_until, msg, msg_until, next_scan
        ui = 'normal'
        b_menu.swallow(); b_up.swallow(); b_down.swallow()
        if changed:
            save(); changed = False
            if oled:
                msg, msg_until = 'Saved', time.ticks_add(now, 1500)
            else:
                flash(3)
        redraw, next_scan = True, 0
        wake_until = time.ticks_add(now, OLED_TIMEOUT * 1000)

    while True:
        if wdt: wdt.feed()
        now = time.ticks_ms()
        em, eu, ed = b_menu.poll(now), b_up.poll(now), b_down.poll(now)

        # --- buttons
        if ui == 'normal':
            if 'short' in em and hw_ok:
                mode = 'manual'
                try:
                    select_input(1 - cur_input); was_locked = False
                except OSError:
                    hw_ok = False
                log('manual:', NAME[cur_input])
                redraw, wake_until = True, time.ticks_add(now, OLED_TIMEOUT * 1000)
            elif 'long' in em:
                mode = 'auto'; next_scan = 0
                flash(2); log('auto mode')
                redraw, wake_until = True, time.ticks_add(now, OLED_TIMEOUT * 1000)
            elif 'longer' in em:
                ui, ui_last, changed = 'position', now, False
                b_menu.swallow(); redraw = True
                log('picture-position mode, now 0x%02X' % picture['hpos'])
            elif ('press' in eu or 'press' in ed) and hw_ok:
                ui, ui_last, changed = 'menu', now, False
                b_up.swallow(); b_down.swallow()     # the opening press doesn't change anything
                oled_find(); redraw = True
                log('picture menu:', LABEL[MENU[menu_item]])
        elif ui == 'menu':
            k = MENU[menu_item]
            if b_up.down and b_down.down:
                if not both_done:
                    both_done = True
                    b_up.swallow(); b_down.swallow()
                    picture[k] = _clamp(k, DEFAULTS[k])
                    try:
                        apply_picture((k,))
                    except OSError:
                        hw_ok = False
                    changed, redraw, ui_last = True, True, now
                    log(LABEL[k], 'back to default')
            else:
                if not (b_up.down or b_down.down):
                    both_done = False
                for b, ev, d in ((b_up, eu, 1), (b_down, ed, -1)):
                    if 'press' in ev or 'repeat' in ev:
                        big = b.held(now) >= 2000 and k not in ('hpos', 'sharpness')
                        try:
                            if step_setting(k, d * (4 if big else 1)):
                                changed, redraw = True, True
                        except OSError:
                            hw_ok = False
                        ui_last = now
            if 'short' in em:
                menu_item = (menu_item + 1) % len(MENU)
                redraw, ui_last = True, now
                log('picture menu:', LABEL[MENU[menu_item]])
                if not oled:
                    flash(menu_item + 1, both=False)     # item number on the S-Video LED
            elif 'long' in em:
                leave(now); log('menu closed')
            elif time.ticks_diff(now, ui_last) > 10000 and not any_button():
                leave(now); log('menu closed (idle)')
        elif ui == 'position':
            steps = (1 if 'short' in em else 0) - (1 if ('long' in em or 'repeat' in em) else 0)
            steps += (1 if ('press' in eu or 'repeat' in eu) else 0) - (1 if ('press' in ed or 'repeat' in ed) else 0)
            if steps and hw_ok:
                try:
                    if step_setting('hpos', steps):
                        changed = True
                except OSError:
                    hw_ok = False
                redraw, ui_last = True, now
                log('picture position 0x%02X' % picture['hpos'])
            elif not any_button() and time.ticks_diff(now, ui_last) > 8000:
                changed = True                       # always confirm with a save in this mode
                leave(now); log('position mode closed')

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
                if (not locked and mode == 'auto' and ui == 'normal' and not any_button()
                        and time.ticks_diff(now, next_scan) >= 0):
                    locked = scan()
                    next_scan = time.ticks_add(time.ticks_ms(), 1000)
                if locked:
                    s = tvp_std()
                    if s != std:
                        std, redraw = s, True
                    want = is625(s)
                    if want == adv_625:
                        std_votes = 0
                    else:
                        std_votes += 1
                        if std_votes >= 3 or adv_625 is None:   # 3 reads in a row before switching
                            adv_standard(want); std_votes = 0
                            redraw, wake_until = True, time.ticks_add(now, OLED_TIMEOUT * 1000)
                    if not was_locked:
                        time.sleep_ms(100); set_csync_polarity()
                        log('locked:', NAME[cur_input])
            except OSError as e:
                log('I2C error:', e); hw_ok = False
        if locked != was_locked:
            redraw, wake_until = True, time.ticks_add(now, OLED_TIMEOUT * 1000)
        was_locked = locked

        # --- LEDs
        blink = (now // 250) & 1
        if led_pattern:
            t0, n, both = led_pattern
            e = time.ticks_diff(now, t0)
            if e < n * 300:
                on = 1 if e % 300 < 140 else 0
                led_sv.value(on); led_cv.value(on if both else 0)
            else:
                led_pattern = None
        if led_pattern:
            pass
        elif ui != 'normal':
            led_sv.value(blink); led_cv.value(1 - blink)
        else:
            on = 1 if locked else blink
            led_sv.value(on if cur_input == SVIDEO else 0)
            led_cv.value(on if cur_input == COMPOSITE else 0)

        # --- OLED
        if oled:
            if msg and time.ticks_diff(now, msg_until) >= 0:
                msg, redraw = None, True
            awake = (ui != 'normal' or msg is not None or OLED_TIMEOUT == 0
                     or time.ticks_diff(wake_until, now) > 0)
            if awake and redraw:
                if msg:
                    oled_do(draw_text, msg)
                elif ui == 'menu':
                    oled_do(draw_menu, MENU[menu_item], 'MENU: next item')
                elif ui == 'position':
                    oled_do(draw_menu, 'hpos', 'MENU +1, hold -1')
                else:
                    oled_do(draw_status, locked, std)
                redraw = False
            if oled:
                oled_do(oled.power, awake)
            if not awake:
                redraw = True                        # draw fresh when it wakes up

        if DEBUG and time.ticks_diff(now, next_log) >= 0:
            status(); next_log = time.ticks_add(now, 2000)
        time.sleep_ms(20)

if __name__ == '__main__':
    run()
