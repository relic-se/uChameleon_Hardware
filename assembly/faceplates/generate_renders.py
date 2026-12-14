#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 Cooper Dalrymple
#
# SPDX-License-Identifier: GPLv3

"""Render the faceplates as pictures of the finished pedal: laser-burned basswood with the control
holes cut through and flat drawings of the knobs, toggle switches and LED on top.

For each faceplate-fill-<name>.svg this writes render/faceplate-render-<name>.png. The artwork is
burned into a generated basswood texture, the plate is cut to the 86 mm outline with the holes of
faceplate-cut-inner.svg left transparent, and the controls are drawn over the holes:

- knobs: cream Davies 1510 (19.1 mm), top view, one line per finger grip and a pointer line
- toggles: mini SPDT (MTS-102), top view, hex nut on the M6 bushing and the lever thrown sideways
- LED: a red dot in the LED window

Requires Inkscape 1.x (to rasterize the SVGs), Pillow and NumPy.

Usage: python generate_renders.py [--inkscape PATH] [--size PX] [--out DIR] [name ...]
       (names are the <name> in faceplate-fill-<name>.svg; default: every faceplate)
"""
import argparse
import glob
import math
import os
import re
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
INKSCAPE_PATHS = ('C:/Program Files/Inkscape/bin/inkscape.com',
                  '/Applications/Inkscape.app/Contents/MacOS/inkscape')
NOT_FACEPLATES = {'blank', 'default'}

# The fill and cut files share an 86 mm square page with the layer at this shift.
PAGE = 325.03906
SHIFT = (234.33008, 350.55118)
MM = PAGE / 86.0
CORNER = 3.0 * MM

# Colours
OUTLINE = '#4a2c17'     # dark burned brown, so the controls belong with the burn
CREAM = '#efe7d3'       # knob
POINTER = '#1e1a16'
NUT = '#c4c4c4'
BUSHING = '#dcdcdc'
LEVER = '#ececec'
BORE = '#6e6e6e'
LED = '#e2382b'
LED_SHINE = '#f7a59c'
WOOD_LIGHT = (238, 222, 192)
WOOD_DARK = (214, 186, 140)
CHAR = (58, 34, 18)     # centre of a burned line
SCORCH = (150, 98, 52)  # light scorch around it

# Where the controls point. Knobs are in the order of the cut file's pots (top left, top right,
# centre), in degrees clockwise from straight up. Toggles are left then right; True throws the
# lever to the right.
KNOB_ANGLES = (-60, 35, 0)
TOGGLES_RIGHT = (True, False)


def rasterize(inkscape, svg_text, size):
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, 'in.svg'), os.path.join(d, 'out.png')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(svg_text)
        subprocess.run([inkscape, src, '--export-type=png', f'--export-width={size}', f'--export-height={size}',
                        '--export-area-page', f'--export-filename={out}'], check=True, capture_output=True)
        return Image.open(out).convert('RGBA').copy()


def holes():
    """Circles of faceplate-cut-inner.svg as (x, y, r) on the page, sorted into pots, toggles and LED."""
    with open(os.path.join(HERE, 'faceplate-cut-inner.svg'), encoding='utf-8') as f:
        svg = f.read()
    circles = []
    for d in re.findall(r'\sd="m ([-\d.]+),([-\d.]+) a ([-\d.]+),', svg):
        x, y, r = map(float, d)
        circles.append((x - r - SHIFT[0], y - SHIFT[1], r))  # the path starts at the right edge
    led = min(circles, key=lambda c: c[2])
    rest = [c for c in circles if c is not led]
    bottom = max(c[1] for c in rest)
    centre = sorted(c[0] for c in rest)[len(rest) // 2]
    toggles = sorted((c for c in rest if abs(c[1] - bottom) < 1 and abs(c[0] - centre) > 1), key=lambda c: c[0])
    pots = sorted((c for c in rest if c not in toggles), key=lambda c: (c[1], c[0]))
    return pots, toggles, led


def noise(shape, cells, rng):
    """Smooth value noise: a random grid of cells[0] x cells[1] scaled up bicubically."""
    h, w = shape
    grid = (rng.random((cells[0] + 3, cells[1] + 3)) * 255).astype(np.uint8)
    big = Image.fromarray(grid).resize((w + w // cells[1] * 3, h + h // cells[0] * 3), Image.BICUBIC)
    return np.asarray(big, np.float32)[:h, :w] / 255.0


def basswood(size, seed):
    rng = np.random.default_rng(seed)
    shape = (size, size)
    y = np.mgrid[0:size, 0:size][0].astype(np.float32) / size
    warp = noise(shape, (3, 2), rng) * 0.10 + noise(shape, (8, 4), rng) * 0.025
    bands = (np.sin((y + warp) * math.tau * 9.0) * 0.5 + 0.5) ** 3.0  # horizontal grain lines
    shade = 0.55 * bands + 0.30 * noise(shape, (160, 6), rng) + 0.25 * noise(shape, (4, 4), rng)
    shade = ((shade - shade.min()) / (shade.max() - shade.min()))[..., None]
    return np.array(WOOD_LIGHT, np.float32) * (1 - shade) + np.array(WOOD_DARK, np.float32) * shade


def blur(a, radius):
    return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius)), np.float32) / 255.0


def mix(rgb, colour, amount):
    return rgb * (1 - amount[..., None]) + np.array(colour, np.float32) * amount[..., None]


def knob(x, y, angle):
    r, top, grip = 19.1 / 2 * MM, 18.5 / 2 * MM, 4.3 * MM
    half = math.sqrt(top * top - grip * grip)
    return f'''<g transform="translate({x:.2f},{y:.2f}) rotate({angle - 90})">
  <circle r="{r:.2f}" fill="{CREAM}" stroke="{OUTLINE}" stroke-width="1.6"/>
  <g stroke="{OUTLINE}" stroke-width="1.3" stroke-linecap="round">
    <line x1="{-half:.2f}" y1="{-grip:.2f}" x2="{half:.2f}" y2="{-grip:.2f}"/>
    <line x1="{-half:.2f}" y1="{grip:.2f}" x2="{half:.2f}" y2="{grip:.2f}"/>
  </g>
  <line x2="{r - 1.2 * MM:.2f}" stroke="{POINTER}" stroke-width="{1.0 * MM:.2f}" stroke-linecap="round"/>
</g>'''


def toggle(x, y, right):
    # 8 mm hex nut on the 6 mm bushing. The 11 mm lever flares to a 3 mm tip and throws 12 degrees,
    # which puts the tip about 4 mm off centre seen from above.
    nut = 8.0 / math.sqrt(3) * MM
    hexagon = ' '.join(f'{nut * math.cos(math.radians(60 * i)):.2f},{nut * math.sin(math.radians(60 * i)):.2f}' for i in range(6))
    x0, w0, x1, w1 = 0.6 * MM, 1.0 * MM, 4.1 * MM, 1.5 * MM
    return f'''<g transform="translate({x:.2f},{y:.2f})">
  <polygon points="{hexagon}" fill="{NUT}" stroke="{OUTLINE}" stroke-width="1.3" stroke-linejoin="round"/>
  <circle r="{3.0 * MM:.2f}" fill="{BUSHING}" stroke="{OUTLINE}" stroke-width="1.3"/>
  <circle r="{1.9 * MM:.2f}" fill="{BORE}"/>
  <path transform="rotate({0 if right else 180})" fill="{LEVER}" stroke="{OUTLINE}" stroke-width="1.2" stroke-linejoin="round"
        d="M {x0:.2f} {-w0:.2f} L {x1:.2f} {-w1:.2f} A {w1:.2f} {w1:.2f} 0 0 1 {x1:.2f} {w1:.2f} L {x0:.2f} {w0:.2f} A {w0:.2f} {w0:.2f} 0 0 1 {x0:.2f} {-w0:.2f} Z"/>
</g>'''


def led(x, y):
    return f'''<g transform="translate({x:.2f},{y:.2f})">
  <circle r="8" fill="{LED}" stroke="{OUTLINE}" stroke-width="1.4"/>
  <circle cx="-2.4" cy="-2.4" r="2" fill="{LED_SHINE}"/>
</g>'''


def controls(pots, toggles, led_hole):
    body = ''.join(knob(x, y, a) for (x, y, _), a in zip(pots, KNOB_ANGLES))
    body += ''.join(toggle(x, y, right) for (x, y, _), right in zip(toggles, TOGGLES_RIGHT))
    body += led(*led_hole[:2])
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{PAGE}" height="{PAGE}" viewBox="0 0 {PAGE} {PAGE}">{body}</svg>'


def render(inkscape, name, size, seed, out_dir, layout):
    pots, toggles, led_hole = layout
    k = size / PAGE
    with open(os.path.join(HERE, f'faceplate-fill-{name}.svg'), encoding='utf-8') as f:
        art = np.asarray(rasterize(inkscape, f.read(), size), np.float32)[..., 3] / 255.0

    # Burn the artwork into the wood: a light scorch around each line and a dark core that still
    # lets some grain through.
    rgb = basswood(size, seed)
    rgb = mix(rgb, SCORCH, 0.30 * blur(art, 4.0 * k))
    rgb = mix(rgb, SCORCH, 0.55 * blur(art, 1.6 * k))
    core = rgb * 0.25 + np.array(CHAR, np.float32) * 0.75
    rgb = rgb * (1 - art[..., None]) + core * art[..., None]

    # Cut the outline and the holes (supersampled for smooth edges), and char the cut edges.
    ss = 4
    cut = Image.new('L', (size * ss, size * ss), 0)
    draw = ImageDraw.Draw(cut)
    draw.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], radius=CORNER * k * ss, fill=255)
    for x, y, r in pots + toggles + [led_hole]:
        draw.ellipse([(x - r) * k * ss, (y - r) * k * ss, (x + r) * k * ss, (y + r) * k * ss], fill=0)
    alpha = np.asarray(cut.resize((size, size), Image.LANCZOS), np.float32) / 255.0
    rgb = mix(rgb, CHAR, 0.6 * blur(1 - alpha, 1.2 * k))

    plate = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), 'RGBA')
    plate.alpha_composite(rasterize(inkscape, controls(pots, toggles, led_hole), size))
    path = os.path.join(out_dir, f'faceplate-render-{name}.png')
    plate.save(path, optimize=True)
    return path


def main():
    ap = argparse.ArgumentParser(description='Render faceplate-fill-*.svg as burned basswood with controls.')
    ap.add_argument('--inkscape', help='Inkscape executable (default: found on PATH or in the usual install location)')
    ap.add_argument('--size', type=int, default=650, help='width and height of each PNG in pixels (default: 650)')
    ap.add_argument('--seed', type=int, default=3, help='seed of the wood grain (default: 3)')
    ap.add_argument('--out', default=os.path.join(HERE, 'render'), help='output directory (default: render/)')
    ap.add_argument('names', nargs='*', help='faceplates to render, e.g. echo (default: all)')
    args = ap.parse_args()

    inkscape = args.inkscape or shutil.which('inkscape') or next((p for p in INKSCAPE_PATHS if os.path.exists(p)), None)
    if not inkscape:
        raise SystemExit('Inkscape not found: pass --inkscape')

    names = args.names or sorted(
        m.group(1) for m in (re.fullmatch(r'faceplate-fill-(.+)\.svg', os.path.basename(p)) for p in glob.glob(os.path.join(HERE, 'faceplate-fill-*.svg')))
        if m and m.group(1) not in NOT_FACEPLATES)
    os.makedirs(args.out, exist_ok=True)
    layout = holes()
    for name in names:
        print(render(inkscape, name, args.size, args.seed, args.out, layout))


if __name__ == '__main__':
    main()
