# Changelog

## 1.0.0

First release. Tested on KiCad 10.0.8 (Windows).

- Rule-based placement: clearances to tracks, pads/holes, vias and the board edge; courtyards,
  rule areas and keep-out nets/footprints; pour coverage on required layers; never inside
  another net's pour on the outer layers; through inner planes only well inside them.
- Live, to-scale preview in the dialog: the clearances, and the pattern applied to a sample
  board, redrawn as you type.
- Patterns: fill, staggered grid, square grid; optional edge fence.
- Settings saved as `via_stitching.json` next to the board.
- New vias go into one group; reruns replace the previous run; one-click removal.
- Command-line runner (`plugins/cli.py`).
