#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 Cooper Dalrymple
#
# SPDX-License-Identifier: GPLv3

"""Generate the uChameleon faceplates for the CircuitPython programs.

For each program in P this writes two files next to this script:

  faceplate-<name>.svg       editable faceplate: template outline, cut line and holes, with live
                             Montserrat ExtraBold text
  faceplate-fill-<name>.svg  86 x 86 mm print/etch file: all artwork and text outlined into one
                             filled path

The outline, cut line, holes and stock knob/LED indicators are copied from
faceplate-distortion.svg, which must sit next to this script.

Requires fontTools (pip install fonttools) and the static Montserrat ExtraBold and ExtraBold
Italic TTFs (https://github.com/JulietaUla/Montserrat, fonts/ttf), passed with --fonts.

Usage: python generate_faceplates.py --fonts <dir with Montserrat TTFs> [program ...]
"""
import argparse
import math
import os
import re
import xml.etree.ElementTree as ET
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ap = argparse.ArgumentParser(description='Generate uChameleon faceplate SVGs.')
ap.add_argument('--fonts', required=True, help='directory holding Montserrat-ExtraBold.ttf and Montserrat-ExtraBoldItalic.ttf')
ap.add_argument('--out', default=os.path.dirname(os.path.abspath(__file__)),
                help='faceplates directory (holds faceplate-distortion.svg; output is written here)')
ap.add_argument('programs', nargs='*', help='only generate these programs (default: all)')
ARGS = ap.parse_args()
FACE_DIR, FONT_DIR, ONLY = ARGS.out, ARGS.fonts, ARGS.programs

INK = '{http://www.inkscape.org/namespaces/inkscape}'

# ---------------------------------------------------------------- geometry
CX = {'pot0': (283.46457, 426.33072), 'pot2': (510.23622, 426.33072), 'pot1': (396.85039, 528.37797),
      'led0': (396.85039, 426.33072), 'sw0': (283.46457, 528.37793), 'sw1': (510.23622, 528.37793),
      'btn0': (283.46457, 727.37012), 'btn1': (510.23622, 727.37012)}
Y_LABEL_TOP = 482.02097     # pot0 / pot2 labels
Y_LABEL_MID = 584.25385     # pot1 / sw labels
Y_SW_SMALL = 531.17792      # 8px words
Y_SW_NUM = 532.11127        # 10.67px numbers
SW_OFF_DX, SW_ON_DX = -28.16301, 28.07446
Y_BTN = 665.19995
Y_TITLE = 631.26025
X_CENTER = 396.85039
Y_DEVICE = 384.32101

# ---------------------------------------------------------------- fonts
class Font:
    def __init__(self, path):
        self.f = TTFont(path)
        self.cmap = self.f.getBestCmap()
        self.gs = self.f.getGlyphSet()
        self.hmtx = self.f['hmtx']
        self.upm = self.f['head'].unitsPerEm
        self.kern = self._load_kern()

    def _load_kern(self):
        gpos = self.f['GPOS'].table
        idx = set()
        for fr in gpos.FeatureList.FeatureRecord:
            if fr.FeatureTag == 'kern':
                idx.update(fr.Feature.LookupListIndex)
        subs = []
        for i in sorted(idx):
            lk = gpos.LookupList.Lookup[i]
            for st in lk.SubTable:
                if lk.LookupType == 9:
                    st = st.ExtSubTable
                subs.append(st)
        return subs

    def pair(self, a, b):
        for st in self.kern:
            if getattr(st, 'Format', None) == 1:
                cov = st.Coverage.glyphs
                if a in cov:
                    ps = st.PairSet[cov.index(a)]
                    for r in ps.PairValueRecord:
                        if r.SecondGlyph == b:
                            v = r.Value1
                            return getattr(v, 'XAdvance', 0) or 0
            elif getattr(st, 'Format', None) == 2:
                if a in st.Coverage.glyphs:
                    c1 = st.ClassDef1.classDefs.get(a, 0)
                    c2 = st.ClassDef2.classDefs.get(b, 0)
                    v = st.Class1Record[c1].Class2Record[c2].Value1
                    x = getattr(v, 'XAdvance', 0) or 0
                    if x:
                        return x
        return 0

    def glyphs(self, s):
        return [self.cmap[ord(c)] for c in s]

    def width(self, s, size):
        g = self.glyphs(s)
        w = sum(self.hmtx[n][0] for n in g) + sum(self.pair(g[i], g[i + 1]) for i in range(len(g) - 1))
        return w * size / self.upm

    def outline(self, s, size, x, y, anchor='middle'):
        g = self.glyphs(s)
        w = self.width(s, size)
        x0 = x - {'start': 0, 'middle': w / 2, 'end': w}[anchor]
        sc = size / self.upm
        out = []
        cx = 0
        for i, n in enumerate(g):
            pen = SVGPathPen(self.gs, ntos=lambda v: ('%.4f' % v).rstrip('0').rstrip('.'))
            m = (sc, 0, 0, -sc, x0 + cx * sc, y)
            self.gs[n].draw(TransformPen(pen, m))
            out.append(pen.getCommands())
            cx += self.hmtx[n][0] + (self.pair(n, g[i + 1]) if i + 1 < len(g) else 0)
        return ' '.join(o for o in out if o)


FB = Font(os.path.join(FONT_DIR, 'Montserrat-ExtraBold.ttf'))
FI = Font(os.path.join(FONT_DIR, 'Montserrat-ExtraBoldItalic.ttf'))

# ---------------------------------------------------------------- shape helpers (all filled, nonzero, CCW-normalised)
def area(pts):
    return sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts))) / 2

def poly(pts, hole=False):
    if (area(pts) > 0) == hole:
        pts = pts[::-1]
    return 'M ' + ' L '.join('%.3f,%.3f' % p for p in pts) + ' Z'

def arcpts(cx, cy, r, a0, a1, n=None):
    n = n or max(4, int(abs(a1 - a0) * r / 1.2))
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]

def capsule(p, q, w):
    a = math.atan2(q[1] - p[1], q[0] - p[0])
    return poly(arcpts(q[0], q[1], w / 2, a - math.pi / 2, a + math.pi / 2, 10) +
                arcpts(p[0], p[1], w / 2, a + math.pi / 2, a + 3 * math.pi / 2, 10))

def stroke_smooth(pts, w):
    """Offset a smooth polyline into a filled outline with round caps."""
    L, R = [], []
    n = len(pts)
    for i in range(n):
        a = pts[max(i - 1, 0)]; b = pts[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1
        nx, ny = -dy / d, dx / d
        L.append((pts[i][0] + nx * w / 2, pts[i][1] + ny * w / 2))
        R.append((pts[i][0] - nx * w / 2, pts[i][1] - ny * w / 2))
    ae = math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0])
    as_ = math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])
    cap_e = arcpts(pts[-1][0], pts[-1][1], w / 2, ae + math.pi / 2, ae - math.pi / 2, 10)
    cap_s = arcpts(pts[0][0], pts[0][1], w / 2, as_ - math.pi / 2, as_ - 3 * math.pi / 2, 10)
    return poly(L + cap_e[1:-1] + R[::-1] + cap_s[1:-1])

def stroke_poly(pts, w):
    """Polyline with corners: union of capsules (same winding)."""
    return ' '.join(capsule(pts[i], pts[i + 1], w) for i in range(len(pts) - 1))

def circle(cx, cy, r):
    return poly(arcpts(cx, cy, r, 0, 2 * math.pi, 48)[:-1])

def rect_frame(x, y, w, h, sw):
    o = [(x - sw / 2, y - sw / 2), (x + w + sw / 2, y - sw / 2), (x + w + sw / 2, y + h + sw / 2), (x - sw / 2, y + h + sw / 2)]
    i = [(x + sw / 2, y + sw / 2), (x + w - sw / 2, y + sw / 2), (x + w - sw / 2, y + h - sw / 2), (x + sw / 2, y + h - sw / 2)]
    return poly(o) + ' ' + poly(i, hole=True)

def fn_pts(f, x0, x1, n=80):
    return [(x0 + (x1 - x0) * i / n, f(i / n)) for i in range(n + 1)]

# ---------------------------------------------------------------- selector indicator (matches standard ring style)
R_IN, R_IN2, R_OUT2, R_OUT = 37.795277, 39.68504, 45.354332, 47.244095
TICK_HALF = 1.98  # linear half-width of a tick

def ring_indicator(cx, cy, n, sweep=150.0):
    """Ring like the stock indicators, with n evenly spaced ticks (ends included)."""
    def P(r, deg):  # deg clockwise from 12 o'clock
        a = math.radians(deg - 90)
        return (cx + r * math.cos(a), cy + r * math.sin(a))
    end = sweep + math.degrees(TICK_HALF / R_OUT2) * 1.0
    outer = [P(R_OUT, -end + 2 * end * i / 160) for i in range(161)] + \
            [P(R_IN, end - 2 * end * i / 160) for i in range(161)]
    d = [poly(outer)]
    angs = [-sweep + 2 * sweep * k / (n - 1) for k in range(n)]
    for a0, a1 in zip(angs, angs[1:]):
        w = []
        for r, sgn in ((R_OUT2, 1), (R_IN2, -1)):
            h = math.degrees(TICK_HALF / r)
            lo, hi = a0 + h, a1 - h
            seg = [P(r, lo + (hi - lo) * i / 40) for i in range(41)]
            w += seg if sgn > 0 else seg[::-1]
        d.append(poly(w, hole=True))
    return ' '.join(d), angs

# ---------------------------------------------------------------- small wave icons
def wave_icon(kind, cx, cy, w=12.0, h=7.5, sw=1.6):
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    if kind == 'sine':
        return stroke_smooth(fn_pts(lambda t: cy - h / 2 * math.sin(2 * math.pi * t), x0, x1, 40), sw)
    if kind == 'tri':
        return stroke_poly([(x0, cy), (x0 + w / 4, y0), (x0 + 3 * w / 4, y1), (x1, cy)], sw)
    if kind == 'saw_up':
        return stroke_poly([(x0, y1), (cx, y0), (cx, y1), (x1, y0)], sw)
    if kind == 'saw_down':
        return stroke_poly([(x0, y0), (cx, y1), (cx, y0), (x1, y1)], sw)
    if kind == 'square':
        return stroke_poly([(x0, y1), (x0, y0), (cx, y0), (cx, y1), (x1, y1), (x1, y0)], sw)
    raise ValueError(kind)

# ---------------------------------------------------------------- title art (drawn around origin, ~ height 26, baseline-centred at y=0 => spans -13..13)
SW = 3.4

def art_chorus():
    d = []
    for k, off in enumerate((-7.5, 0, 7.5)):
        d.append(stroke_smooth(fn_pts(lambda t, k=k, off=off: off - 3.2 * math.sin(2 * math.pi * (1.5 * t + k * 0.15)), -14, 14, 60), SW * 0.8))
    return ' '.join(d), 28

def art_filter():
    # resonant band-pass peak
    pts = fn_pts(lambda t: 9 - 21 * math.exp(-((t - 0.5) / 0.12) ** 2), -15, 15, 80)
    return stroke_smooth(pts, SW), 30

def art_flanger():
    # comb filter response: row of notches
    d = []
    for k in range(4):
        x0 = -16 + k * 8
        d.append(stroke_smooth(fn_pts(lambda t: 9 - 17 * math.sin(math.pi * t), x0, x0 + 8, 30), SW * 0.8))
    return ' '.join(d), 32

def art_multi():
    # three effects in a chain
    d = []
    for x in (-12, 0, 12):
        d.append(circle(x, 0, 5.3)); d.append(poly(arcpts(x, 0, 5.3 - 2.6, 0, 2 * math.pi, 40)[:-1], hole=True))
    d.append(capsule((-6.7, 0), (-5.3, 0), 2.6)); d.append(capsule((5.3, 0), (6.7, 0), 2.6))
    return ' '.join(d), 34

def art_phaser():
    a = stroke_smooth(fn_pts(lambda t: -8 * math.sin(2 * math.pi * 1.25 * t), -15, 15, 80), SW * 0.85)
    b = fn_pts(lambda t: 8 * math.sin(2 * math.pi * 1.25 * t), -15, 15, 80)
    # dashed second wave
    out, step = [], 9
    for i in range(0, len(b) - 1, step):
        seg = b[i:i + 6]
        if len(seg) > 1:
            out.append(stroke_smooth(seg, SW * 0.6))
    return a + ' ' + ' '.join(out), 30

def art_reverb():
    hs = [24, 17, 12, 8.5, 6, 4]
    d = []
    for i, h in enumerate(hs):
        x = -14 + i * 5.6
        d.append(capsule((x, 12 - h + 1.5), (x, 10.5), 3.0))
    return ' '.join(d), 31

def art_sampler():
    hs = [4, 10, 22, 16, 24, 13, 18, 9, 12, 5, 7, 3]
    d = []
    for i, h in enumerate(hs):
        x = -16.5 + i * 3.0
        d.append(capsule((x, -h / 2 + 1), (x, h / 2 - 1), 1.9))
    return ' '.join(d), 35

def art_stutter():
    d = []
    blocks = [(-16, -10), (-7, -4), (-1, 5), (8, 10.5), (13.5, 16)]
    for a, b in blocks:
        d.append(rect_fill(a, -10, b - a, 20))
    return ' '.join(d), 32

def rect_fill(x, y, w, h):
    return poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])

def art_synth():
    pts = [(-15, 9), (-5, -9), (-5, 9), (5, -9), (5, 9), (15, -9)]
    return stroke_poly(pts, SW * 0.9), 30

def art_tremolo():
    pts = fn_pts(lambda t: -(2 + 8 * (0.5 - 0.5 * math.cos(2 * math.pi * t))) * math.sin(2 * math.pi * 4 * t), -16, 16, 200)
    return stroke_smooth(pts, SW * 0.6), 32

def art_vibrato():
    def f(t):
        ph = 2 * math.pi * (3.5 * t + 0.35 * math.sin(2 * math.pi * t))
        return -8 * math.sin(ph)
    return stroke_smooth(fn_pts(f, -16, 16, 200), SW * 0.75), 32

# ---------------------------------------------------------------- table icons (drawn around 0,0, ~13 x 13)
def ellipse(cx, cy, rx, ry, hole=False):
    return poly([(cx + rx * math.cos(2 * math.pi * i / 40), cy + ry * math.sin(2 * math.pi * i / 40)) for i in range(40)], hole)

def icon_piano():
    w, h, t = 13.0, 11.0, 1.3
    d = [rect_frame(-w / 2, -h / 2, w, h, t)]
    kw = w / 4
    for i in range(1, 4):
        x = -w / 2 + i * kw
        d.append(rect_fill(x - 0.45, -h / 2, 0.9, h))           # white key divider
        d.append(rect_fill(x - 1.3, -h / 2, 2.6, h * 0.58))     # black key
    return ' '.join(d)

def rotate_d(dstr, deg):
    c, sn = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    def rep(m):
        x, y = float(m.group(1)), float(m.group(2))
        return '%.3f,%.3f' % (x * c - y * sn, x * sn + y * c)
    return re.sub(r'(-?\d+\.?\d*),(-?\d+\.?\d*)', rep, dstr)

def chaikin(pts, n=2):
    for _ in range(n):
        out = []
        for i in range(len(pts)):
            p, q = pts[i], pts[(i + 1) % len(pts)]
            out += [(0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]), (0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1])]
        pts = out
    return pts

def icon_cello():
    # upright cello, then laid on its side with the neck up to the right
    d = [ellipse(0, 3.4, 3.6, 3.5), ellipse(0, -1.7, 2.8, 2.7),
         capsule((0, -3.6), (0, -8.2), 1.3), circle(0, -8.9, 1.05),
         capsule((0, 6.3), (0, 8.0), 0.9)]
    return rotate_d(' '.join(d), 45)

def icon_voice():
    head = [(-1.0, -6.3), (1.5, -5.6), (2.8, -3.8), (3.0, -2.0), (4.4, 0.3), (3.0, 0.9), (3.3, 1.6),
            (2.8, 2.2), (3.1, 2.9), (2.4, 3.7), (1.0, 4.0), (0.8, 6.5), (-4.2, 6.5), (-3.8, 3.0),
            (-5.3, 1.0), (-5.6, -2.0), (-4.5, -4.8), (-2.8, -6.0)]
    return poly([(x + 0.6, y) for x, y in chaikin(head, 2)])

def icon_meow():
    d = [ellipse(0, 1.2, 5.6, 4.8),
         poly([(-5.4, -0.6), (-4.9, -6.4), (-1.2, -3.2)]), poly([(5.4, -0.6), (4.9, -6.4), (1.2, -3.2)])]
    return ' '.join(d)

TABLE_ICONS = {'piano': icon_piano, 'cello': icon_cello, 'voice': icon_voice, 'meow': icon_meow}

# ---------------------------------------------------------------- program definitions
P = {
    'chorus':  dict(title='CHORUS', art=art_chorus, pots=('MIX', 'RATE', 'DEPTH'),
                    sw0=('FILTER', 'OFF', 'ON'), sw1=('VOICES', '2', '4'), btn=('FAST', 'BYPASS')),
    'filter':  dict(title='FILTER', art=art_filter, pots=('FREQ', 'RES', 'RATE'),
                    sw0=('POLES', '1', '2'), sw1=('LFO', 'OFF', 'ON'), btn=('AUTO', 'BYPASS')),
    'flanger': dict(title='FLANGER', art=art_flanger, pots=('DELAY', 'DEPTH', 'RATE'),
                    sw0=('FEEDBACK', 'LO', 'HI'), sw1=('INVERT', 'OFF', 'ON'), btn=('INFINITE', 'BYPASS')),
    'multi':   dict(title='MULTI', art=art_multi, pots=('PHASER', 'DRIVE', 'ECHO'),
                    sw0=('STAGES', '6', '12'), sw1=('FILTER', 'OFF', 'ON'), btn=('INFINITE', 'BYPASS')),
    'phaser':  dict(title='PHASER', art=art_phaser, pots=('RATE', 'DEPTH', 'FEEDBACK'),
                    table=('8 STAGES', '16 STAGES', '24 STAGES', '32 STAGES'), btn=('TAP', 'BYPASS')),
    'reverb':  dict(title='REVERB', art=art_reverb, pots=('SIZE', 'DAMP', 'MIX'),
                    sw0=('FILTER', 'OFF', 'ON'), sw1=('SHIMMER', 'OFF', 'ON'), btn=('INFINITE', 'BYPASS')),
    'sampler': dict(title='SAMPLER', art=art_sampler, pots=('MIX', 'SENSE', 'LEVEL'),
                    table=('PIANO', 'CELLO', 'VOICE', 'MEOW'), table_icons=('piano', 'cello', 'voice', 'meow'),
                    btn=('HOLD', 'BYPASS')),
    'stutter': dict(title='STUTTER', art=art_stutter, pots=('RATE', 'PATTERN', 'DEPTH'),
                    selector=dict(n=8), table=('SPEED x2', 'SPEED x4', 'SPEED /2', 'SPEED /4'), btn=('MOD', 'BYPASS')),
    'synth':   dict(title='SYNTH', art=art_synth, pots=('MIX', 'SENSE', 'LEVEL'),
                    table=('FAT BASS', 'SLOW PAD', 'BENDER', 'ACID'), btn=('HOLD', 'BYPASS')),
    'tremolo': dict(title='TREMOLO', art=art_tremolo, pots=('RATE', 'WAVE', 'DEPTH'),
                    selector=dict(n=5, icons=('tri', 'sine', 'saw_up', 'saw_down', 'square')),
                    table=('SPEED x2', 'SPEED x4', 'SPEED /2', 'SPEED /4'), btn=('MOD', 'BYPASS')),
    'vibrato': dict(title='VIBRATO', art=art_vibrato, pots=('RATE', 'WAVE', 'DEPTH'),
                    selector=dict(n=5, icons=('tri', 'sine', 'saw_up', 'saw_down', 'square')),
                    table=('SPEED x2', 'SPEED x4', 'SPEED /2', 'SPEED /4'), btn=('MOD', 'BYPASS')),
}

# ---------------------------------------------------------------- source template parts
src = ET.parse(os.path.join(FACE_DIR, 'faceplate-distortion.svg')).getroot()
byl = {e.get(INK + 'label'): e for e in src.iter() if e.get(INK + 'label')}
OUTLINE_D = byl['outline'].get('d')
CUT_D = byl['cut-outer'].get('d')
HOLES = [(e.get(INK + 'label'), e.get('d'), e.get('style')) for e in byl['holes']]
IND = {k: byl[k].get('d') for k in ('indicator-led0', 'indicator-mod0', 'indicator-mod1', 'indicator-mod2')}
LED_STYLE = byl['indicator-led0'].get('style')

# ---------------------------------------------------------------- builders
def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;')

class Doc:
    def __init__(self):
        self.text = []   # (label, s, size, x, y, anchor, italic)

    def t(self, label, s, size, x, y, anchor='middle', italic=False):
        self.text.append((label, s, size, x, y, anchor, italic))


def text_el(label, s, size, x, y, anchor, italic):
    fam = "'Montserrat Ultra-Bold Italic'" if italic else "'Montserrat Ultra-Bold'"
    al = {'start': 'start', 'middle': 'center', 'end': 'end'}[anchor]
    st = (f"font-style:{'italic' if italic else 'normal'};font-variant:normal;font-weight:800;font-stretch:normal;"
          f"font-size:{size}px;font-family:Montserrat;-inkscape-font-specification:{fam};text-align:{al};"
          f"text-anchor:{anchor};fill:#000000;fill-opacity:1;stroke-width:0")
    return (f'<text xml:space="preserve" style="{st}" x="{x:.5f}" y="{y:.5f}" id="text-{label}" '
            f'inkscape:label="{label}"><tspan sodipodi:role="line" id="tspan-{label}" x="{x:.5f}" y="{y:.5f}">{esc(s)}</tspan></text>')


def build(name, cfg):
    d = Doc()
    groups = {'indicators': [], 'labels': [], 'title': [], 'table': []}

    # device label
    d.t('label-device', 'μChameleon', 16, 397.2077, Y_DEVICE, italic=True)
    groups['labels'].append('label-device')

    # indicators
    sel = cfg.get('selector')
    groups['indicators'].append(('indicator-led0', IND['indicator-led0']))
    groups['indicators'].append(('indicator-mod0', IND['indicator-mod0']))
    groups['indicators'].append(('indicator-mod2', IND['indicator-mod2']))
    if sel:
        cx, cy = CX['pot1']
        ring, angs = ring_indicator(cx, cy, sel['n'])
        groups['indicators'].append(('indicator-mod1', ring))
        if 'icons' in sel:
            dd = []
            for kind, a in zip(sel['icons'], angs):
                r = 59
                rad = math.radians(a - 90)
                dd.append(wave_icon(kind, cx + r * math.cos(rad), cy + r * math.sin(rad)))
            groups['indicators'].append(('indicator-mod1-icons', ' '.join(dd)))
    else:
        groups['indicators'].append(('indicator-mod1', IND['indicator-mod1']))

    # pot labels
    p0, p1, p2 = cfg['pots']
    d.t('label-pot0', p0, 13.3333, CX['pot0'][0], Y_LABEL_TOP)
    d.t('label-pot2', p2, 13.3333, CX['pot2'][0], Y_LABEL_TOP)
    d.t('label-pot1', p1, 13.3333, CX['pot1'][0], Y_LABEL_MID + (10 if sel and 'icons' in sel else 0))
    groups['labels'] += ['label-pot0', 'label-pot1', 'label-pot2']

    # switches
    table = cfg.get('table')
    for sw in ('sw0', 'sw1'):
        x = CX[sw][0]
        if table:
            off, on, nm = '0', '1', None
        elif cfg.get(sw):
            nm, off, on = cfg[sw]
        else:
            continue
        num = len(off) <= 2 and len(on) <= 2 and not off.isalpha()
        size, y = (10.6667, Y_SW_NUM) if num or off.startswith('x') else (8, Y_SW_SMALL)
        d.t(f'label-{sw}-off', off, size, x + SW_OFF_DX, y, 'end')
        d.t(f'label-{sw}-on', on, size, x + SW_ON_DX, y, 'start')
        groups['labels'] += [f'label-{sw}-off', f'label-{sw}-on']
        if nm:
            d.t(f'label-{sw}', nm, 13.3333, x, Y_LABEL_MID)
            groups['labels'].append(f'label-{sw}')

    # buttons
    for b, s in zip(('btn0', 'btn1'), cfg['btn']):
        if s:
            d.t(f'label-{b}', s, 13.3333, CX[b][0], Y_BTN)
            groups['labels'].append(f'label-{b}')

    # table (same geometry as the distortion faceplate's mode table)
    if table:
        k = 0.74074066
        tx = lambda x: x * k - 251.89387
        ty = lambda y: y * k + 221.23833
        cell, sw = 18.897638, 1.88976
        x0, y0 = 672.65521, 479.3548
        pad = 4.92883
        icons = cfg.get('table_icons')
        ICON_W, ICON_GAP = 13.0, 4.0
        maxw = max(FB.width(row, 13.3333) for row in table)
        namew = pad + maxw + (ICON_GAP + ICON_W if icons else 0) + pad
        table_right = tx(x0 + 2 * cell + namew) + sw * k / 2
        frames = []
        bits = ((0, 0), (0, 1), (1, 0), (1, 1))
        for r, (row, (b0, b1)) in enumerate(zip(table, bits)):
            yy = y0 + r * cell
            for c, (xx, w) in enumerate(((x0, cell), (x0 + cell, cell), (x0 + 2 * cell, namew))):
                frames.append(rect_frame(tx(xx), ty(yy), w * k, cell * k, sw * k))
            base = ty(yy + 14.11548)
            fs = 13.3333 * k
            d.t(f'table-{r}-sw0', str(b0), fs, tx(x0 + cell / 2), base)
            d.t(f'table-{r}-sw1', str(b1), fs, tx(x0 + 1.5 * cell), base)
            d.t(f'table-{r}-name', row, fs, tx(x0 + 2 * cell + pad), base, 'start')
            if icons:
                icx = x0 + 2 * cell + pad + maxw + ICON_GAP + ICON_W / 2
                icy = yy + cell / 2
                groups['table'].append((f'table-{r}-icon', transform_d(TABLE_ICONS[icons[r]](), k, tx(icx), ty(icy))))
            groups['table'] += [f'table-{r}-sw0', f'table-{r}-sw1', f'table-{r}-name']
        groups['table'].insert(0, ('table-frame', ' '.join(frames)))

    # title + art
    art_d, art_w = cfg['art']()
    AS = 1.3
    art_d = transform_d(art_d, AS, 0, 0); art_w *= AS
    size = 32
    gap = 7
    tw = FB.width(cfg['title'], size)
    total = tw + gap + art_w
    if table:
        scale = 0.68146189
        left_edge = table_right + 8
        cx_title = (left_edge + 548.0) / 2
    else:
        scale = 1.0
        cx_title = X_CENTER
    # layout in unscaled space around (0,0) then transform
    ox = -total / 2
    base_y = Y_TITLE
    # transform: scale about (cx_title, title centre)
    yc = base_y - 11.2
    tf = lambda x, y: (cx_title + (x) * scale, yc + (y - yc) * scale)
    tx0, ty0 = tf(ox, base_y)
    d.t('label-title', cfg['title'], size * scale, tx0, ty0, 'start')
    groups['title'].append('label-title')
    ax, ay = tf(ox + tw + gap + art_w / 2, yc)
    art_d = transform_d(art_d, scale, ax, ay)
    groups['title'].append(('art-title', art_d))

    return d, groups


def transform_d(dstr, s, dx, dy):
    def rep(m):
        x, y = float(m.group(1)), float(m.group(2))
        return '%.3f,%.3f' % (x * s + dx, y * s + dy)
    return re.sub(r'(-?\d+\.?\d*),(-?\d+\.?\d*)', rep, dstr)


HEADER = '''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<!-- Created with Inkscape (http://www.inkscape.org/) -->

<svg
   version="1.1"
   id="svg1"
   width="{w}"
   height="{h}"
   viewBox="0 0 {vw} {vh}"
   sodipodi:docname="{doc}"
   inkscape:version="1.4.2 (ebf0e940, 2025-05-08)"
   xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
   xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
   xmlns="http://www.w3.org/2000/svg"
   xmlns:svg="http://www.w3.org/2000/svg">
  <defs
     id="defs1" />
  <sodipodi:namedview
     id="namedview1"
     pagecolor="#505050"
     bordercolor="#eeeeee"
     borderopacity="1"
     inkscape:showpageshadow="0"
     inkscape:pageopacity="0"
     inkscape:pagecheckerboard="0"
     inkscape:deskcolor="#505050"
     inkscape:current-layer="g1"
     showguides="false">
    <inkscape:page
       x="0"
       y="0"
       inkscape:label="1"
       id="page1"
       width="{w}"
       height="{h}"
       margin="0"
       bleed="0" />
  </sodipodi:namedview>
'''


def render_main(name, d, groups):
    texts = {t[0]: t for t in d.text}
    out = [HEADER.format(w='345.82675', h='442.20468', vw='345.82675', vh='442.20467', doc=f'faceplate-{name}.svg')]
    out.append('  <g id="g1" inkscape:groupmode="layer" inkscape:label="template" transform="translate(-223.937,-340.15751)">\n')
    out.append(f'    <path id="outline" d="{OUTLINE_D}" style="fill:none;stroke:#000000;stroke-width:0.377953;stroke-linecap:butt;stroke-linejoin:miter;stroke-miterlimit:10;stroke-dasharray:none;stroke-opacity:1" inkscape:label="outline" sodipodi:insensitive="true" />\n')
    out.append(f'    <path id="cut-outer" style="fill-opacity:0.0969479;stroke-width:0" inkscape:label="cut-outer" d="{CUT_D}" sodipodi:insensitive="true" />\n')
    out.append('    <g id="holes" inkscape:label="holes" sodipodi:insensitive="true">\n')
    for lbl, dd, st in HOLES:
        out.append(f'      <path id="{lbl}" style="{st}" inkscape:label="{lbl}" d="{dd}" />\n')
    out.append('    </g>\n')
    for g in ('indicators', 'labels', 'table', 'title'):
        if not groups[g]:
            continue
        out.append(f'    <g id="{g}" inkscape:label="{g}">\n')
        for item in groups[g]:
            if isinstance(item, tuple):
                lbl, dd = item
                st = LED_STYLE if lbl == 'indicator-led0' else 'fill:#000000;fill-opacity:1;stroke:none'
                out.append(f'      <path id="{lbl}" style="{st}" inkscape:label="{lbl}" d="{dd}" />\n')
            else:
                out.append('      ' + text_el(*texts[item]) + '\n')
        out.append('    </g>\n')
    out.append('  </g>\n</svg>\n')
    return ''.join(out)


def absolutize_start(dstr):
    """Make a path's leading relative moveto absolute so paths can be concatenated."""
    dstr = dstr.strip()
    if not dstr.startswith('m'):
        return dstr
    m = re.match(r'm\s*(-?[\d.]+(?:e-?\d+)?)[ ,]+(-?[\d.]+(?:e-?\d+)?)\s*', dstr)
    rest = dstr[m.end():]
    head = 'M %s,%s ' % (m.group(1), m.group(2))
    if rest and (rest[0].isdigit() or rest[0] in '-.'):
        head += 'l '
    return head + rest


def render_fill(name, d, groups):
    texts = {t[0]: t for t in d.text}
    parts = []
    for g in ('indicators', 'labels', 'table', 'title'):
        for item in groups[g]:
            if isinstance(item, tuple):
                parts.append(absolutize_start(item[1]))
            else:
                lbl, s, size, x, y, anchor, italic = texts[item]
                parts.append((FI if italic else FB).outline(s, size, x, y, anchor))
    out = [HEADER.format(w='325.03906', h='325.03937', vw='325.03906', vh='325.03936', doc=f'faceplate-fill-{name}.svg')]
    out.append('  <g id="g1" inkscape:groupmode="layer" inkscape:label="template" transform="translate(-234.33008,-350.55118)">\n')
    out.append(f'    <path id="fill" style="fill:#000000;fill-opacity:1;fill-rule:nonzero;stroke:none" inkscape:label="fill" d="{" ".join(parts)}" />\n')
    out.append('  </g>\n</svg>\n')
    return ''.join(out)


for name, cfg in P.items():
    if ONLY and name not in ONLY:
        continue
    d, groups = build(name, cfg)
    with open(os.path.join(FACE_DIR, f'faceplate-{name}.svg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(render_main(name, d, groups))
    with open(os.path.join(FACE_DIR, f'faceplate-fill-{name}.svg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(render_fill(name, d, groups))
    print('wrote', name)
