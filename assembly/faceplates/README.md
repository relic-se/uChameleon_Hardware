# Faceplates

One faceplate per program in [uChameleon_CircuitPython](https://github.com/relic-se/uChameleon_CircuitPython/tree/main/programs).

| File | Purpose |
|-|-|
| `faceplate-<program>.svg` | Editable faceplate with the enclosure outline, the 86 × 86 mm cut line, the holes and live Montserrat ExtraBold text |
| `faceplate-fill-<program>.svg` | 86 × 86 mm print/etch file with all artwork and text outlined into a single filled path |
| `faceplate-cut-outer.svg`, `faceplate-cut-inner.svg` | Cut lines for the faceplate outline and the control holes |
| `faceplate-template.svg`, `faceplate-default.svg` | Blank template and generic control labels |

## Making a faceplate

Draw `faceplate-<program>.svg` by hand in Inkscape, starting from `faceplate-template.svg`. Keep the template layer (enclosure outline, cut line and holes) in place, and use Montserrat Bold, ExtraBold or ExtraBold Italic for text. Any stroke other than a rectangle's has to be turned into a path first (Path > Stroke to Path).

Then build the fill file with `generate_fills.py`. It reads each faceplate, drops the template, outlines the text, applies every transform and writes `faceplate-fill-<program>.svg` as a single filled path. Template pieces are recognised by their `outline`, `cut-outer` or `holes` label, by being partly transparent, or by matching the template's enclosure outline. Don't edit the fill files by hand; they are overwritten.

Requirements:

- Python 3 with [fontTools](https://github.com/fonttools/fonttools) (`pip install fonttools`)
- The static `Montserrat-Bold.ttf`, `Montserrat-ExtraBold.ttf` and `Montserrat-ExtraBoldItalic.ttf` from [JulietaUla/Montserrat](https://github.com/JulietaUla/Montserrat/tree/master/fonts/ttf) (SIL Open Font License)

```sh
# every faceplate
python assembly/faceplates/generate_fills.py --fonts path/to/montserrat/ttf

# only some
python assembly/faceplates/generate_fills.py --fonts path/to/montserrat/ttf echo sampler
```
