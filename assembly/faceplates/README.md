# Faceplates

One faceplate per program in [uChameleon_CircuitPython](https://github.com/relic-se/uChameleon_CircuitPython/tree/main/programs).

| File | Purpose |
|-|-|
| `faceplate-<program>.svg` | Editable faceplate with the enclosure outline, the 86 × 86 mm cut line, the holes and live Montserrat ExtraBold text |
| `faceplate-fill-<program>.svg` | 86 × 86 mm print/etch file with all artwork and text outlined into a single filled path |
| `faceplate-cut-outer.svg`, `faceplate-cut-inner.svg` | Cut lines for the faceplate outline and the control holes |
| `faceplate-template.svg`, `faceplate-default.svg` | Blank template and generic control labels |

## Making a faceplate

Draw `faceplate-<program>.svg` by hand in Inkscape, starting from `faceplate-template.svg`. Keep the template layer (enclosure outline, cut line and holes) in place.

Then build the fill file with `generate_fills.py`. For each faceplate it drops the template, moves the page to the 86 mm fill frame, and has Inkscape ungroup everything, convert text and shapes to paths, turn strokes into fills and union it all into one path. Template pieces are recognised by their `outline`, `cut-outer` or `holes` label, by being partly transparent, or by matching the template's enclosure outline. Don't edit the fill files by hand; they are overwritten.

Requirements:

- Python 3 and [Inkscape](https://inkscape.org/) 1.x. The script finds Inkscape on `PATH` or in its usual Windows or macOS install location; otherwise pass `--inkscape`.
- The fonts the faceplates use: Montserrat Bold, ExtraBold and ExtraBold Italic. Either install them, or pass `--fonts` with a folder holding the static TTFs from [JulietaUla/Montserrat](https://github.com/JulietaUla/Montserrat/tree/master/fonts/ttf) (SIL Open Font License). Before converting, the script checks that Inkscape can find every font a faceplate uses, and stops if one would be substituted.

```sh
# every faceplate
python assembly/faceplates/generate_fills.py

# only some, with fonts that aren't installed
python assembly/faceplates/generate_fills.py --fonts path/to/montserrat/ttf echo sampler
```
