# Via Stitching for KiCad

Places stitching vias for one net, usually GND, only where every rule you set allows it. The
dialog shows the rules to scale as you type, and the settings are saved next to the board, so
the stitching can be redone the same way after every layout change.

![The Via Stitching dialog, with the live clearance and pattern preview](docs/dialog.png)

## What it checks

A via goes in only when all of these pass. Distances are measured copper to copper.

| Rule | Settings |
|---|---|
| Spacing between new vias, in a fill, staggered or square-grid pattern | `pitch`, `pattern`, `scan_step` |
| Clearance to tracks, to pads and drilled holes, and to existing vias, on every layer | `clear_track`, `clear_pad`, `clear_via` |
| Clearance to the board edge and cutouts | `edge_clearance` |
| Outside part courtyards (both sides), with a margin | `avoid_courtyards`, `courtyard_margin` |
| Away from chosen nets (wildcards) and parts | `keepout_nets`, `keepout_footprints`, with distances |
| Fully inside the net's pour on the layers you name, and on a minimum number of layers | `required_layers`, `min_net_layers` |
| Never inside another net's pour on the outer layers | `protect_other_pours` |
| On inner layers, through another net's plane only well inside it, never on its edge or across a split | automatic; `plane_layers` / `plane_nets` restrict it further |
| Optional row of vias along the board edge | `fence`, `fence_inset`, `fence_pitch` |
| Rule areas that forbid vias | always respected |

## Install

**Plugin and Content Manager:** search for *Via Stitching*, once the package is listed there.

**By hand:** copy the `plugins` folder to your KiCad user plugin folder and name it
`via_stitching`, e.g. `Documents\KiCad\10.0\scripting\plugins\via_stitching` on Windows. Then
in the PCB editor choose **Tools → External Plugins → Refresh Plugins**.

## Use

Open **Tools → External Plugins → Via stitching** (or its toolbar button), check the rules
against the preview, and press **Place vias**. When it finishes you get the number of vias,
the spacing achieved, and how many candidate spots each rule turned down.

- **Group:** all new vias go into one group. With *Replace the vias from the last run* ticked,
  a rerun replaces them instead of adding a second set.
- **Remove stitching** deletes the group's vias.
- **Undo:** Ctrl+Z undoes a run.
- **Settings:** saved to `via_stitching.json` beside the `.kicad_pcb`, so they can be versioned
  with the board.

## Command line

The same engine runs without the GUI, using KiCad's bundled Python:

```
"C:/Program Files/KiCad/10.0/bin/python.exe" plugins/cli.py my_board.kicad_pcb --pitch 3
```

Options: `--out FILE`, `--pattern fill|grid|staggered`, `--net NAME`, `--remove`,
`--save-config`. Settings come from `via_stitching.json` next to the board when it exists.
Close the board in KiCad first, because the command overwrites it unless `--out` is given.

## Compatibility

Tested on KiCad 10.0.8 on Windows. It uses KiCad's classic `pcbnew` Python API, which KiCad
has deprecated in favour of its newer IPC API. A future KiCad release that removes the classic
API will need a port.

Two KiCad 10 binding problems are worked around:

- **Deleting a group corrupts the bindings.** Deleting a `PCB_GROUP` from Python corrupts SWIG's
  type table, so later `board.Tracks()` calls return a bare `SwigPyObject`. The emptied group is
  kept and reused instead.
- **Bulk add/remove only works through the native calls.** `BOARD.Remove(item, mode)` doesn't
  accept a mode, so bulk removal goes through `RemoveNative`.

## Development

- `tools/make_icon.py` redraws the icons, and `tools/screenshot.py BOARD` recaptures
  `docs/dialog.png`. Run both with KiCad's Python.
- `tools/build_pcm.py` builds the Plugin and Content Manager zip into `dist/` and prints the
  hash and sizes for the repository listing.

## License

MIT, see [LICENSE](LICENSE).
