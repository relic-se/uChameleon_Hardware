#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 Cooper Dalrymple
#
# SPDX-License-Identifier: GPLv3

"""Build the faceplate-fill-<name>.svg print/etch files from the hand-made faceplates.

Each faceplate-<name>.svg is drawn in Inkscape on the template (enclosure outline, 86 mm cut line
and control holes). This script reads it, drops the template, outlines the Montserrat text,
applies every transform and writes all of the artwork as a single filled path in an 86 x 86 mm
document: faceplate-fill-<name>.svg.

What is dropped as template: anything labelled outline, cut-outer/outer-cut or holes, anything
partly transparent (the cut-line and hole overlays), anything hidden, and the unfilled stroked
enclosure outline. Supported artwork: filled paths, rects, circles and ellipses, stroked rects
(drawn as frames) and text in Montserrat Bold, ExtraBold or ExtraBold Italic. Any other stroke has to be
turned into a path in Inkscape first (Path > Stroke to Path); the script stops and names it.

Requires fontTools (pip install fonttools) and the static Montserrat-Bold.ttf,
Montserrat-ExtraBold.ttf and Montserrat-ExtraBoldItalic.ttf
(https://github.com/JulietaUla/Montserrat, fonts/ttf).

Usage: python generate_fills.py --fonts <dir with Montserrat TTFs> [name ...]
       (names are the <name> in faceplate-<name>.svg; default: every faceplate)
"""
import argparse
import glob
import math
import os
import re
import xml.etree.ElementTree as ET

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
SVG = '{http://www.w3.org/2000/svg}'
INK = '{http://www.inkscape.org/namespaces/inkscape}'

# Faceplates are drawn on a 345.83 x 442.20 page whose layer is shifted by SOURCE_SHIFT; fill files
# are 86 mm square with their layer shifted by FILL_SHIFT. Both shifts map to the same inner
# coordinates, so the artwork is written in those.
SOURCE_SHIFT = (-223.937, -340.15751)
FILL_SHIFT = (-234.33008, -350.55118)
FILL_SIZE = ('325.03906', '325.03937', '0 0 325.03906 325.03936')
FONT_FILES = {(700, False): 'Montserrat-Bold.ttf', (800, False): 'Montserrat-ExtraBold.ttf',
              (800, True): 'Montserrat-ExtraBoldItalic.ttf'}
TEMPLATE_LABELS = {'outline', 'cut-outer', 'outer-cut', 'holes'}
NOT_FACEPLATES = {'template'}

# ---------------------------------------------------------------- affine transforms (a, b, c, d, e, f)
IDENTITY = (1, 0, 0, 1, 0, 0)

def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f)

def parse_transform(s):
    m = IDENTITY
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', s or ''):
        v = [float(x) for x in re.findall(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', args)]
        if name == 'translate':
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale':
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == 'matrix':
            t = tuple(v)
        elif name == 'rotate':
            r = math.radians(v[0])
            t = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        else:
            raise ValueError(f'unsupported transform {name}')
        m = mul(m, t)
    return m

def apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f

# ---------------------------------------------------------------- path data
NUM = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
ARGS = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7, 'Z': 0}

def tokens(d):
    for cmd, args in re.findall(r'([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)', d):
        if cmd in 'Aa':  # arc flags may be written without separators ("a 5,5 0 0110,10")
            nums, rest = [], args
            while True:
                rest = rest.lstrip(' ,\t\n\r')
                if not rest:
                    break
                k = len(nums) % 7
                m = re.match(r'[01]' if k in (3, 4) else NUM, rest)
                nums.append(float(m.group(0)))
                rest = rest[m.end():]
        else:
            nums = [float(x) for x in re.findall(NUM, args)]
        yield cmd, nums

def transform_path(d, m):
    """Rewrite path data in absolute commands with transform m applied."""
    det = m[0] * m[3] - m[1] * m[2]
    scale = math.sqrt(abs(det))
    if abs(m[0] - m[3] * (1 if det > 0 else -1)) > 1e-6 or abs(m[1] + m[2] * (1 if det > 0 else -1)) > 1e-6:
        raise ValueError('only uniform scale, rotation, flip and translation are supported')
    rot = math.degrees(math.atan2(m[1], m[0]))
    out = []
    x = y = sx = sy = 0.0
    P = lambda px, py: '%.4f,%.4f' % apply(m, px, py)
    for cmd, v in tokens(d):
        up, rel = cmd.upper(), cmd.islower()
        if up == 'Z':
            out.append('Z'); x, y = sx, sy
            continue
        n = ARGS[up]
        for i in range(0, len(v), n):
            a = v[i:i + n]
            if up == 'H':
                a = [a[0] + (x if rel else 0), y]; seg = 'L'
            elif up == 'V':
                a = [x, a[0] + (y if rel else 0)]; seg = 'L'
            elif up == 'A':
                ex, ey = a[5] + (x if rel else 0), a[6] + (y if rel else 0)
                sweep = int(a[4]) if det > 0 else 1 - int(a[4])
                out.append('A %.4f,%.4f %.4f %d %d %s' % (a[0] * scale, a[1] * scale, a[2] + rot, int(a[3]), sweep, P(ex, ey)))
                x, y = ex, ey
                continue
            else:
                if rel:
                    a = [c + (x if j % 2 == 0 else y) for j, c in enumerate(a)]
                seg = 'L' if (up == 'M' and i > 0) else up
            if seg == 'M':
                sx, sy = a[0], a[1]
            out.append(seg + ' ' + ' '.join(P(a[j], a[j + 1]) for j in range(0, len(a), 2)))
            x, y = a[-2], a[-1]
    return ' '.join(out)

# ---------------------------------------------------------------- text
class Font:
    def __init__(self, path):
        self.f = TTFont(path)
        self.cmap = self.f.getBestCmap()
        self.gs = self.f.getGlyphSet()
        self.hmtx = self.f['hmtx']
        self.upm = self.f['head'].unitsPerEm
        gpos = self.f['GPOS'].table
        idx = {i for fr in gpos.FeatureList.FeatureRecord if fr.FeatureTag == 'kern' for i in fr.Feature.LookupListIndex}
        self.kern = [st.ExtSubTable if lk.LookupType == 9 else st
                     for lk in (gpos.LookupList.Lookup[i] for i in sorted(idx)) for st in lk.SubTable]

    def pair(self, a, b):
        for st in self.kern:
            if st.Format == 1 and a in st.Coverage.glyphs:
                for r in st.PairSet[st.Coverage.glyphs.index(a)].PairValueRecord:
                    if r.SecondGlyph == b:
                        return getattr(r.Value1, 'XAdvance', 0) or 0
            elif st.Format == 2 and a in st.Coverage.glyphs:
                v = st.Class1Record[st.ClassDef1.classDefs.get(a, 0)].Class2Record[st.ClassDef2.classDefs.get(b, 0)].Value1
                if getattr(v, 'XAdvance', 0):
                    return v.XAdvance
        return 0

    def outline(self, s, size, x, y, anchor):
        g = [self.cmap[ord(c)] for c in s]
        adv = [self.hmtx[n][0] + (self.pair(n, g[i + 1]) if i + 1 < len(g) else 0) for i, n in enumerate(g)]
        sc = size / self.upm
        x0 = x - {'start': 0, 'middle': sum(adv) * sc / 2, 'end': sum(adv) * sc}[anchor]
        out, cx = [], 0
        for n, a in zip(g, adv):
            pen = SVGPathPen(self.gs)
            self.gs[n].draw(pen)
            if pen.getCommands():
                out.append(transform_path(pen.getCommands(), (sc, 0, 0, -sc, x0 + cx * sc, y)))
            cx += a
        return ' '.join(out)

# ---------------------------------------------------------------- shapes
def area(pts):
    return sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))) / 2

def poly(pts, ccw):
    if (area(pts) > 0) != ccw:
        pts = pts[::-1]
    return 'M ' + ' L '.join('%.4f,%.4f' % p for p in pts) + ' Z'

def rect_pts(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]

def ellipse_d(cx, cy, rx, ry):
    return 'M %s,%s A %s,%s 0 1 0 %s,%s A %s,%s 0 1 0 %s,%s Z' % (cx + rx, cy, rx, ry, cx - rx, cy, rx, ry, cx + rx, cy)

# ---------------------------------------------------------------- faceplate -> fill
def style_of(e):
    return dict(kv.strip().split(':', 1) for kv in e.get('style', '').split(';') if ':' in kv)

def num(v):
    return float(re.match(NUM, v).group(0))

class Converter:
    def __init__(self, fonts, outline_d):
        self.fonts = fonts
        self.outline_d = outline_d

    def run(self, path):
        root = ET.parse(path).getroot()
        self.parts, self.name = [], os.path.basename(path)
        # artwork is written in inner coordinates: undo the faceplate layer's shift
        self.walk(root, (1, 0, 0, 1, -SOURCE_SHIFT[0], -SOURCE_SHIFT[1]), {})
        return ' '.join(self.parts)

    def walk(self, e, m, inherited):
        tag = e.tag.replace(SVG, '')
        if tag in ('defs', 'title', 'desc', 'metadata') or e.tag.endswith('namedview'):
            return
        st = {**inherited, **style_of(e)}
        if (e.get(INK + 'label') or '') in TEMPLATE_LABELS or st.get('display') == 'none':
            return
        if any(float(style_of(e).get(k, 1)) < 1 for k in ('opacity', 'fill-opacity')):
            return
        m = mul(m, parse_transform(e.get('transform')))
        if tag in ('svg', 'g'):
            for c in e:
                self.walk(c, m, {k: v for k, v in st.items() if k not in ('opacity', 'display')})
        elif tag == 'text':
            self.text(e, m, st)
        elif tag in ('path', 'rect', 'circle', 'ellipse'):
            self.shape(e, tag, m, st)
        else:
            raise ValueError(f'{self.name}: unsupported <{tag}> {e.get("id")}')

    def shape(self, e, tag, m, st):
        filled = st.get('fill', '#000000') != 'none'
        stroked = st.get('stroke', 'none') != 'none' and num(st.get('stroke-width', '1')) > 0
        if tag == 'path' and not filled and e.get('d') == self.outline_d:
            return  # the enclosure outline
        if tag == 'rect':
            x, y, w, h = (float(e.get(k, 0)) for k in ('x', 'y', 'width', 'height'))
            if stroked:
                sw = num(st['stroke-width']) / 2
                self.parts.append(transform_path(poly(rect_pts(x - sw, y - sw, w + 2 * sw, h + 2 * sw), True), m))
                if not filled:
                    self.parts.append(transform_path(poly(rect_pts(x + sw, y + sw, w - 2 * sw, h - 2 * sw), False), m))
            elif filled:
                self.parts.append(transform_path(poly(rect_pts(x, y, w, h), True), m))
            return
        if stroked:
            raise ValueError(f'{self.name}: stroked <{tag}> {e.get("id")}: use Path > Stroke to Path in Inkscape')
        if not filled:
            return
        if tag == 'path':
            d = e.get('d')
        elif tag == 'circle':
            r = float(e.get('r'))
            d = ellipse_d(float(e.get('cx', 0)), float(e.get('cy', 0)), r, r)
        else:
            d = ellipse_d(float(e.get('cx', 0)), float(e.get('cy', 0)), float(e.get('rx')), float(e.get('ry')))
        self.parts.append(transform_path(d, m))

    def text(self, e, m, st):
        runs = [(e, st)] if e.text and e.text.strip() else []
        runs += [(t, {**st, **style_of(t)}) for t in e.iter(SVG + 'tspan') if t.text and t.text.strip()]
        for node, s in runs:
            family = s.get('font-family', '').strip("'\"")
            if family != 'Montserrat':
                raise ValueError(f'{self.name}: text "{node.text}" uses {family}, not Montserrat')
            weight = {'normal': 400, 'bold': 700}.get(s.get('font-weight', 'normal'), None) or int(s['font-weight'])
            font = self.fonts.get((weight, s.get('font-style') == 'italic'))
            if font is None:
                raise ValueError(f'{self.name}: no Montserrat font for weight {weight} {s.get("font-style", "")} ("{node.text}")')
            x = float(node.get('x', e.get('x', 0)))
            y = float(node.get('y', e.get('y', 0)))
            d = font.outline(node.text, num(s['font-size']), x, y, s.get('text-anchor', 'start'))
            self.parts.append(transform_path(d, m))


FILL = '''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<!-- Generated by generate_fills.py from {src}. Edit that file, not this one. -->
<svg
   version="1.1"
   id="svg1"
   width="{w}"
   height="{h}"
   viewBox="{vb}"
   xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
   xmlns="http://www.w3.org/2000/svg">
  <g id="g1" inkscape:groupmode="layer" inkscape:label="fill" transform="translate({tx},{ty})">
    <path id="fill" style="fill:#000000;fill-opacity:1;fill-rule:nonzero;stroke:none" d="{d}" />
  </g>
</svg>
'''


def main():
    ap = argparse.ArgumentParser(description='Build faceplate-fill-*.svg from the faceplates.')
    ap.add_argument('--fonts', required=True, help='directory holding the static Montserrat Bold, ExtraBold and ExtraBoldItalic TTFs')
    ap.add_argument('names', nargs='*', help='faceplates to convert, e.g. echo (default: all)')
    args = ap.parse_args()
    fonts = {k: Font(os.path.join(args.fonts, f)) for k, f in FONT_FILES.items()}
    template = ET.parse(os.path.join(HERE, 'faceplate-template.svg')).getroot()
    outline_d = next(e.get('d') for e in template.iter(SVG + 'path') if e.get(INK + 'label') == 'outline')
    conv = Converter(fonts, outline_d)

    names = args.names or sorted(
        n for n in (re.fullmatch(r'faceplate-(.+)\.svg', os.path.basename(p)).group(1) for p in glob.glob(os.path.join(HERE, 'faceplate-*.svg')))
        if not n.startswith(('fill-', 'cut-')) and n not in NOT_FACEPLATES)
    for name in names:
        src = f'faceplate-{name}.svg'
        d = conv.run(os.path.join(HERE, src))
        with open(os.path.join(HERE, f'faceplate-fill-{name}.svg'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(FILL.format(src=src, w=FILL_SIZE[0], h=FILL_SIZE[1], vb=FILL_SIZE[2],
                                tx=FILL_SHIFT[0], ty=FILL_SHIFT[1], d=d))
        print('wrote', f'faceplate-fill-{name}.svg')


if __name__ == '__main__':
    main()
