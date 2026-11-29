# Faceplates

One faceplate per program in [uChameleon_CircuitPython](https://github.com/relic-se/uChameleon_CircuitPython/tree/main/programs).

| File | Purpose |
|-|-|
| `faceplate-<program>.svg` | Editable faceplate with the enclosure outline, the 86 × 86 mm cut line, the holes and live Montserrat ExtraBold text |
| `faceplate-fill-<program>.svg` | 86 × 86 mm print/etch file with all artwork and text outlined into a single filled path |
| `faceplate-cut-outer.svg`, `faceplate-cut-inner.svg` | Cut lines for the faceplate outline and the control holes |
| `faceplate-template.svg`, `faceplate-default.svg` | Blank template and generic control labels |

## Generating faceplates

`generate_faceplates.py` writes both SVGs for chorus, filter, flanger, multi, phaser, reverb, sampler, stutter, synth, tremolo and vibrato. Each program's labels, switch tables and title art are set in the `P` table near the middle of the script. The distortion, echo and pitch shift faceplates were drawn by hand in Inkscape and are not generated.

Requirements:

- Python 3 with [fontTools](https://github.com/fonttools/fonttools) (`pip install fonttools`)
- The static `Montserrat-ExtraBold.ttf` and `Montserrat-ExtraBoldItalic.ttf` from [JulietaUla/Montserrat](https://github.com/JulietaUla/Montserrat/tree/master/fonts/ttf) (SIL Open Font License)

```sh
# all generated programs
python assembly/faceplates/generate_faceplates.py --fonts path/to/montserrat/ttf

# only some
python assembly/faceplates/generate_faceplates.py --fonts path/to/montserrat/ttf sampler synth
```

The template outline, cut line, holes and stock knob and LED indicators are read from `faceplate-distortion.svg`, so keep that file next to the script.
