#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 Cooper Dalrymple
#
# SPDX-License-Identifier: GPLv3

"""Build the faceplate-fill-<name>.svg print/etch files from the hand-made faceplates, using Inkscape.

For each faceplate-<name>.svg this drops the template (enclosure outline, cut line and holes),
moves the page to the 86 x 86 mm fill frame, then has Inkscape convert text and shapes to paths,
turn strokes into fills and union everything into a single path.

Template pieces are anything labelled outline, cut-outer/outer-cut or holes, anything partly
transparent (the cut-line and hole overlays), anything hidden, and the enclosure outline itself.

Requires Inkscape 1.x and the fonts the faceplates use (Montserrat Bold, ExtraBold and
ExtraBold Italic). Install them, or pass --fonts with a directory of the TTFs. The script checks
that Inkscape can find every font before converting, so a missing font can't be silently replaced.

Usage: python generate_fills.py [--inkscape PATH] [--fonts DIR] [name ...]
       (names are the <name> in faceplate-<name>.svg; default: every faceplate)
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SVG = 'http://www.w3.org/2000/svg'
INK = 'http://www.inkscape.org/namespaces/inkscape'
for prefix, uri in (('', SVG), ('inkscape', INK), ('sodipodi', 'http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd')):
    ET.register_namespace(prefix, uri)

# Faceplates put their layer at SOURCE_SHIFT on a 345.83 x 442.20 page; the fill frame is the
# 86 mm cut square, which puts the same layer at FILL_SHIFT on a 325.04 square page.
SOURCE_SHIFT = 'translate(-223.937,-340.15751)'
FILL_SHIFT = 'translate(-234.33008,-350.55118)'
FILL_SIZE = ('325.03906', '325.03937', '0 0 325.03906 325.03936')
TEMPLATE_LABELS = {'outline', 'cut-outer', 'outer-cut', 'holes'}
NOT_FACEPLATES = {'template'}
# Ungroup down to the layer first (so group transforms are applied to the artwork and the union
# lands directly in the layer), then convert to paths, outline strokes and union.
UNGROUP_PASSES = 6
ACTIONS = ('unlock-all;unhide-all;' + 'select-all:no-layers;selection-ungroup;' * UNGROUP_PASSES +
           'select-all:no-groups;object-to-path;object-stroke-to-path;'
           'select-all:no-groups;path-union;export-plain-svg;export-filename:{out};export-do')
INKSCAPE_PATHS = ('C:/Program Files/Inkscape/bin/inkscape.com',
                  '/Applications/Inkscape.app/Contents/MacOS/inkscape')


def style(e):
    return dict(kv.strip().split(':', 1) for kv in e.get('style', '').split(';') if ':' in kv)


def is_template(e, outline_d):
    s = style(e)
    return ((e.get(f'{{{INK}}}label') or '') in TEMPLATE_LABELS or s.get('display') == 'none'
            or any(float(re.match(r'[\d.]+', s.get(k, '1')).group(0)) < 1 for k in ('opacity', 'fill-opacity'))
            or (e.get('d') is not None and e.get('d') == outline_d))


def prune(parent, outline_d):
    for child in list(parent):
        if is_template(child, outline_d):
            parent.remove(child)
        else:
            prune(child, outline_d)


def prepare(src, dst, outline_d):
    """Copy a faceplate without its template, with the page moved to the fill frame."""
    tree = ET.parse(src)
    root = tree.getroot()
    prune(root, outline_d)
    root.set('width', FILL_SIZE[0])
    root.set('height', FILL_SIZE[1])
    root.set('viewBox', FILL_SIZE[2])
    layer = root.find(f'{{{SVG}}}g')
    if layer.get('transform', '').replace(' ', '') != SOURCE_SHIFT:
        raise ValueError(f'{os.path.basename(src)}: expected the layer at {SOURCE_SHIFT}')
    layer.set('transform', FILL_SHIFT)
    tree.write(dst, encoding='utf-8', xml_declaration=True)


def finish(src_name, path):
    """Tidy Inkscape's output: drop empty groups and check that one plain path is left."""
    tree = ET.parse(path)
    root = tree.getroot()
    removed = True
    while removed:  # a group can become empty once its own empty groups are gone
        removed = False
        for parent in list(root.iter()):
            for child in list(parent):
                if child.tag == f'{{{SVG}}}g' and not len(child):
                    parent.remove(child)
                    removed = True
    layer = root.find(f'{{{SVG}}}g')
    paths = list(root.iter(f'{{{SVG}}}path'))
    leftovers = [e.tag for e in root.iter() if e.tag.split('}')[1] not in ('svg', 'defs', 'g', 'path')]
    if len(paths) != 1 or leftovers:
        raise RuntimeError(f'{src_name}: expected one path after the union, got {len(paths)} paths and {leftovers}')
    if list(layer) != paths or paths[0].get('transform'):
        raise RuntimeError(f'{src_name}: the union did not end up as a plain path directly in the layer')
    paths[0].set('id', 'fill')
    paths[0].set('style', 'fill:#000000;fill-opacity:1;fill-rule:nonzero;stroke:none')
    root.find(f'{{{SVG}}}g').set('id', 'g1')
    ET.indent(tree, '  ')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n')
        f.write(f'<!-- Generated by generate_fills.py from {src_name}. Edit that file, not this one. -->\n')
        f.write(ET.tostring(root, encoding='unicode') + '\n')


def fonts_used(paths):
    used = set()
    for p in paths:
        for text in ET.parse(p).getroot().iter(f'{{{SVG}}}text'):
            for e in [text, *text.iter(f'{{{SVG}}}tspan')]:
                if e.text and e.text.strip():
                    s = {**style(text), **style(e)}
                    used.add((s.get('font-family', '').strip('\'"'), s.get('font-weight', 'normal'), s.get('font-style', 'normal')))
    return sorted(used)


def check_fonts(inkscape, env, used, tmp):
    """Stop if Inkscape would substitute a font: a missing font measures the same as a made-up one."""
    probe = os.path.join(tmp, 'font-probe.svg')
    texts = []
    for i, (family, weight, slant) in enumerate(used):
        for kind, fam in (('real', family), ('fake', 'NoSuchFontAtAll')):
            texts.append(f'<text id="{kind}{i}" x="0" y="{40 * (i + 1)}" style="font-family:{fam};font-weight:{weight};'
                         f'font-style:{slant};font-size:20px">WAVESHAPE μChameleon</text>')
    with open(probe, 'w', encoding='utf-8') as f:
        f.write(f'<svg xmlns="{SVG}" width="1000" height="{40 * len(used) + 40}">{"".join(texts)}</svg>')
    out = subprocess.run([inkscape, probe, '--query-all'], env=env, capture_output=True, text=True, check=True).stdout
    width = {row.split(',')[0]: float(row.split(',')[3]) for row in out.splitlines() if row.count(',') == 4}
    missing = [u for i, u in enumerate(used) if abs(width[f'real{i}'] - width[f'fake{i}']) < 1e-3]
    if missing:
        raise SystemExit('Inkscape cannot find these fonts (install them or pass --fonts):\n  '
                         + '\n  '.join(f'{f} weight {w} {s}' for f, w, s in missing))


def main():
    ap = argparse.ArgumentParser(description='Build faceplate-fill-*.svg from the faceplates with Inkscape.')
    ap.add_argument('--inkscape', help='Inkscape executable (default: found on PATH or in the usual install location)')
    ap.add_argument('--fonts', help='extra directory of font files for Inkscape to use, if they are not installed')
    ap.add_argument('names', nargs='*', help='faceplates to convert, e.g. echo (default: all)')
    args = ap.parse_args()

    inkscape = args.inkscape or shutil.which('inkscape') or next((p for p in INKSCAPE_PATHS if os.path.exists(p)), None)
    if not inkscape:
        raise SystemExit('Inkscape not found: pass --inkscape')

    names = args.names or sorted(
        m.group(1) for m in (re.fullmatch(r'faceplate-(.+)\.svg', os.path.basename(p)) for p in glob.glob(os.path.join(HERE, 'faceplate-*.svg')))
        if not m.group(1).startswith(('fill-', 'cut-')) and m.group(1) not in NOT_FACEPLATES)
    sources = [os.path.join(HERE, f'faceplate-{n}.svg') for n in names]
    template = ET.parse(os.path.join(HERE, 'faceplate-template.svg')).getroot()
    outline_d = next(e.get('d') for e in template.iter(f'{{{SVG}}}path') if e.get(f'{{{INK}}}label') == 'outline')

    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        if args.fonts:
            # add the directory to the fonts Inkscape's fontconfig already knows about
            base = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(inkscape))), 'etc', 'fonts', 'fonts.conf')
            conf = os.path.join(tmp, 'fonts.conf')
            with open(conf, 'w', encoding='utf-8') as f:
                f.write('<?xml version="1.0"?>\n<fontconfig>\n'
                        f'  <include ignore_missing="yes">{env.get("FONTCONFIG_FILE", base)}</include>\n'
                        '  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>\n'
                        f'  <dir>{os.path.abspath(args.fonts)}</dir>\n</fontconfig>\n')
            env['FONTCONFIG_FILE'] = conf
        check_fonts(inkscape, env, fonts_used(sources), tmp)

        for name, src in zip(names, sources):
            staged = os.path.join(tmp, f'{name}.svg')
            out = os.path.join(HERE, f'faceplate-fill-{name}.svg')
            prepare(src, staged, outline_d)
            subprocess.run([inkscape, staged, f'--actions={ACTIONS.format(out=out)}'], env=env, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            finish(os.path.basename(src), out)
            print('wrote', os.path.basename(out))


if __name__ == '__main__':
    main()
