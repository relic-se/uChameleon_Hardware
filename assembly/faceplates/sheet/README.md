# Laser-cut faceplate sheet

A 12" × 12" (304.8 mm) layout for cutting every faceplate out of one sheet of basswood. Nine 86 mm plates sit in a 3 × 3 grid with 8 mm gaps, and each plate has a different faceplate on each side. You change program by turning the plate over. This works because the control holes are mirror-symmetric left to right.

| Plate | Side A | Side B |
|-|-|-|
| 1 | Distortion | Multi |
| 2 | Echo | Reverb |
| 3 | Pitch shift | Vibrato |
| 4 | Chorus | Flanger |
| 5 | Phaser | Filter |
| 6 | Tremolo | Stutter |
| 7 | Sampler | Synth |
| 8 | Default | Blank |
| 9 | Blank | Blank |

The blank faceplate (`../faceplate-blank.svg`) has only the μChameleon title and the three knob range indicators.

## Cutting

All four files share one coordinate system with the origin at the sheet's top-left corner. Run them with absolute coordinates (in LightBurn, Start From: Absolute Coords), with the sheet's corner at the laser's origin. Don't move the sheet between steps except to flip the blank.

1. **`sheet-1-frame.svg` (cut).** Cuts a 290 mm blank out of the middle of the sheet, with a 12 × 4 mm key notch centred on its top edge. Tape the outer ring down and leave it there. It is the jig for the rest of the job, and because the laser cut it, it is registered to the laser exactly.
2. **`sheet-2-front.svg` (engrave).** Engraves side A.
3. **`sheet-3-back.svg` (engrave).** Flip the blank left to right (keep the notch at the top) and drop it back into the ring, then engrave side B. Because the notch is centred on one edge, the only other way the blank fits is the unflipped way round.
4. **`sheet-4-cut.svg` (cut).** With side B still up, cut the control holes (blue layer) first and the plate outlines (red layer) last, so the plates don't shift while the holes are cut.

Cut through last so any small slop in the frame only shows on side A. Masking or transfer tape on both faces and air assist keep scorch marks off the side facing the bed.

## Rebuilding

```sh
python assembly/faceplates/generate_sheet.py
```

The script places the `faceplate-fill-<name>.svg` files and the `faceplate-cut-inner.svg` / `faceplate-cut-outer.svg` cut lines, so rebuild the fill files after changing a faceplate. The fills must be fully outlined; the script stops and names any fill that still has live text. The pairing is the `PAIRS` table in `generate_sheet.py`.
