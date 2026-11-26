"""Run via stitching without opening KiCad.

Use KiCad's own Python (it has the pcbnew module), e.g. on Windows:

  "C:/Program Files/KiCad/10.0/bin/python.exe" plugins/cli.py BOARD.kicad_pcb [options]

Settings come from via_stitching.json next to the board when it exists; options override them.
  --out FILE        write to FILE instead of overwriting the board
  --pitch MM        --pattern fill|grid|staggered   --net NAME
  --remove          only delete the stitching group, place nothing
  --save-config     write the effective settings to via_stitching.json
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew  # noqa: E402
import engine  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Place stitching vias on a KiCad board.")
    ap.add_argument("board")
    ap.add_argument("--out")
    ap.add_argument("--pitch", type=float)
    ap.add_argument("--pattern", choices=["fill", "grid", "staggered"])
    ap.add_argument("--net")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--save-config", action="store_true")
    a = ap.parse_args()

    board = pcbnew.LoadBoard(a.board)
    s = engine.load_settings(board)
    if a.pitch is not None:
        s.pitch = a.pitch
    if a.pattern:
        s.pattern = a.pattern
    if a.net:
        s.net = a.net

    if a.remove:
        n = engine.remove_group(board, s.group_name)
        print(f"Removed {n} items from group \"{s.group_name}\".")
    else:
        t0 = time.time()
        r = engine.run(board, s, progress=lambda m: print(f"[{time.time() - t0:6.1f} s] {m}", flush=True))
        print(f"[{time.time() - t0:6.1f} s] done")
        print(engine.format_report(r, s))
    if a.save_config:
        print("Settings saved to", engine.save_settings(board, s))
    out = a.out or a.board
    pcbnew.SaveBoard(out, board)
    print("Saved", out)


if __name__ == "__main__":
    main()
