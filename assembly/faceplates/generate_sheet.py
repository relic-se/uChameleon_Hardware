#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 Cooper Dalrymple
#
# SPDX-License-Identifier: GPLv3

"""Lay out double-sided faceplates on a 12" x 12" sheet for a laser cutter.

Nine 86 mm plates sit in a 3 x 3 grid on a 290 mm square blank cut from the middle of the sheet.
Each plate has a different faceplate on each side; you swap programs by turning the plate over.
This works because the control holes are mirror-symmetric left to right.

Files written to sheet/ (all 304.8 mm square, origin at the sheet's top-left corner, so run them
with absolute coordinates and the sheet's corner at the laser's origin):

  sheet-1-frame.svg  CUT     the blank's outline, with a key notch centred on its top edge. Leave
                             the outer ring taped down: it is the jig for the rest of the job.
  sheet-2-front.svg  ENGRAVE side A.
  sheet-3-back.svg   ENGRAVE side B, after flipping the blank left to right back into the ring.
                             The notch only lets it go back in the right way round.
  sheet-4-cut.svg    CUT     the control holes (blue) and then the plate outlines (red), with
                             side B still up.

The fill files must be fully outlined (no live text); the script stops and names any that are not.

Usage: python generate_sheet.py
"""
import argparse
import os
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

PX_PER_MM = 96 / 25.4
SHEET = 12 * 25.4 * PX_PER_MM           # 304.8 mm
BLANK = 290 * PX_PER_MM                 # square trimmed from the middle of the sheet
PLATE = 325.03906                       # 86 mm, size of the fill and cut files
NOTCH_W, NOTCH_D = 12 * PX_PER_MM, 4 * PX_PER_MM
ORIGIN = (-234.33008, -350.55118)       # translate used inside every fill / cut file

BLANK_X = (SHEET - BLANK) / 2
GAP = (BLANK - 3 * PLATE) / 4

# (side A, side B) for each slot, row by row. Side B ends up in the mirrored column.
PAIRS = (
    ('distortion', 'multi'), ('echo', 'reverb'), ('pitchshift', 'vibrato'),
    ('chorus', 'flanger'), ('phaser', 'filter'), ('tremolo', 'stutter'),
    ('sampler', 'synth'), ('default', 'blank'), ('blank', 'blank'),
)

SVG = 'http://www.w3.org/2000/svg'
INK = 'http://www.inkscape.org/namespaces/inkscape'
CUT_HOLES, CUT_OUTLINE, CUT_FRAME = '#0000ff', '#ff0000', '#ff0000'
HAIRLINE = 0.1 * PX_PER_MM


def slot(row, col):
    return (BLANK_X + GAP + col * (PLATE + GAP), BLANK_X + GAP + row * (PLATE + GAP))


def fill_paths(name):
    """Filled path data of a faceplate's fill file, in faceplate (inner) coordinates."""
    root = ET.parse(os.path.join(HERE, f'faceplate-fill-{name}.svg')).getroot()
    layer = root.find(f'{{{SVG}}}g')
    assert layer.get('transform').replace(' ', '') == 'translate(%s,%s)' % ORIGIN, name
    out = []
    for e in layer.iter():
        if e is not layer and e.get('transform'):
            raise ValueError(f'{name}: nested transforms are not supported')
        tag = e.tag.split('}')[1]
        if tag == 'path':
            out.append(e.get('d'))
        elif tag == 'text':
            raise ValueError(f'faceplate-fill-{name}.svg still has live text: outline it before building the sheet')
    return out


def cut_paths(name):
    root = ET.parse(os.path.join(HERE, f'faceplate-cut-{name}.svg')).getroot()
    return [e.get('d') for e in root.iter(f'{{{SVG}}}path')]


def svg(title, layers):
    body = []
    for label, items in layers:
        body.append(f'  <g inkscape:groupmode="layer" inkscape:label="{label}">\n')
        body += [f'    {i}\n' for i in items]
        body.append('  </g>\n')
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
            f'<!-- {title} -->\n'
            f'<svg version="1.1" width="304.8mm" height="304.8mm" viewBox="0 0 {SHEET:.5f} {SHEET:.5f}"\n'
            f'   xmlns="{SVG}" xmlns:inkscape="{INK}">\n' + ''.join(body) + '</svg>\n')


def placed(x, y, inner, label):
    return (f'<g inkscape:label="{label}" transform="translate({x + ORIGIN[0]:.5f},{y + ORIGIN[1]:.5f})">'
            + ''.join(inner) + '</g>')


def path(d, style):
    return f'<path style="{style}" d="{d}" />'


def frame():
    x0, x1 = BLANK_X, BLANK_X + BLANK
    cx = SHEET / 2
    pts = [(x0, x0), (cx - NOTCH_W / 2, x0), (cx - NOTCH_W / 2, x0 + NOTCH_D), (cx + NOTCH_W / 2, x0 + NOTCH_D),
           (cx + NOTCH_W / 2, x0), (x1, x0), (x1, x1), (x0, x1)]
    d = 'M ' + ' L '.join('%.4f,%.4f' % p for p in pts) + ' Z'
    return svg('Step 1: cut the blank out of the sheet (keep the ring in place)',
               [('cut-frame', [path(d, f'fill:none;stroke:{CUT_FRAME};stroke-width:{HAIRLINE:.4f}')])])


def engrave(side):
    items = []
    for i, pair in enumerate(PAIRS):
        row, col = divmod(i, 3)
        if side == 1:
            col = 2 - col  # the blank is flipped left to right, so side B's columns swap
        name = pair[side]
        x, y = slot(row, col)
        items.append(placed(x, y, [path(d, 'fill:#000000;stroke:none') for d in fill_paths(name)], name))
    which = 'A (front)' if side == 0 else 'B (back, after flipping the blank left to right)'
    step = 2 if side == 0 else 3
    return svg(f'Step {step}: engrave side {which}', [(f'engrave-side-{"ab"[side]}', items)])


def cut():
    holes, outlines = [], []
    hole_d, outline_d = cut_paths('inner'), cut_paths('outer')
    for i in range(len(PAIRS)):
        x, y = slot(*divmod(i, 3))
        holes.append(placed(x, y, [path(d, f'fill:none;stroke:{CUT_HOLES};stroke-width:{HAIRLINE:.4f}') for d in hole_d], f'holes-{i}'))
        outlines.append(placed(x, y, [path(d, f'fill:none;stroke:{CUT_OUTLINE};stroke-width:{HAIRLINE:.4f}') for d in outline_d], f'outline-{i}'))
    return svg('Step 4: cut the holes (blue) then the plate outlines (red), side B up',
               [('cut-holes', holes), ('cut-outlines', outlines)])


def main():
    ap = argparse.ArgumentParser(description='Lay out double-sided uChameleon faceplates on a 12" sheet.')
    ap.add_argument('--out', default=os.path.join(HERE, 'sheet'), help='output directory (default: sheet/ next to this script)')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for fn, content in (('sheet-1-frame.svg', frame()), ('sheet-2-front.svg', engrave(0)),
                        ('sheet-3-back.svg', engrave(1)), ('sheet-4-cut.svg', cut())):
        with open(os.path.join(args.out, fn), 'w', encoding='utf-8', newline='\n') as f:
            f.write(content)
        print('wrote', fn)


if __name__ == '__main__':
    main()
