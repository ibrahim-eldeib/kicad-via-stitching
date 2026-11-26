"""Via stitching engine: places stitching vias for one net under explicit rules.

No GUI code here, so the same engine runs from the KiCad plugin dialog and from cli.py.
All distances are in millimetres. A via is placed only where every rule passes:

  * inside the board outline, its copper >= edge_clearance from the edge (cutouts included)
  * its copper >= clear_track from every track, >= clear_pad from every pad and drilled hole,
    and >= clear_via from every existing via, on every copper layer, whatever the net
  * outside every footprint courtyard (both sides) grown by courtyard_margin
  * outside rule areas that forbid vias
  * >= keepout_net_distance from all copper of the keep-out nets, and
    >= keepout_fp_distance from the keep-out footprints
  * on the outer layers: fully inside a pour of the net, or (when protect_other_pours) not
    touching any other net's pour, so it never punches a hole in a surface power pour
  * on inner layers: where it passes through another net's pour (a power plane), fully
    inside that pour and clear of its edges and splits by clear_track
  * on every configured plane layer: fully inside a pour of one of the plane nets
  * fully inside the net's pour on every required layer, and on >= min_net_layers layers
  * >= pitch from every other new via (fence vias: fence_pitch from each other)

Every new via goes into one group (group_name). With replace_existing, the vias already in
that group are deleted first, so a rerun replaces the last run instead of adding to it.
"""
import fnmatch
import json
import math
import os
import collections
from dataclasses import dataclass, asdict, fields

import pcbnew

CONFIG_NAME = "via_stitching.json"


@dataclass
class Settings:
    net: str = "GND"
    via_diameter: float = 0.6
    via_drill: float = 0.3
    pattern: str = "fill"            # fill | grid | staggered
    pitch: float = 3.0               # min centre spacing between new vias
    scan_step: float = 0.5           # candidate step for the "fill" pattern
    clear_track: float = 0.5         # via copper to track copper
    clear_pad: float = 0.5           # via copper to pad copper and drilled holes
    clear_via: float = 1.0           # via copper to existing via copper
    edge_clearance: float = 1.0      # via copper to board edge
    avoid_courtyards: bool = True
    courtyard_margin: float = 0.3
    keepout_nets: str = ""           # e.g. "GND_ISO, HV*, ANT_*"
    keepout_net_distance: float = 2.0
    keepout_footprints: str = ""     # e.g. "U5, J1"
    keepout_fp_distance: float = 2.0
    protect_other_pours: bool = True
    plane_layers: str = ""           # e.g. "In1.Cu" when In1 is a power plane
    plane_nets: str = ""             # e.g. "+3V3"
    required_layers: str = ""        # e.g. "In2.Cu" for a solid ground plane
    min_net_layers: int = 2
    fence: bool = False              # extra row of vias following the board edge
    fence_inset: float = 1.6         # fence via centre to board edge
    fence_pitch: float = 2.0
    group_name: str = "Via stitching"
    replace_existing: bool = True
    refill_zones: bool = True

    @classmethod
    def from_dict(cls, d):
        known = {f.name: f for f in fields(cls)}
        out = cls()
        for k, v in (d or {}).items():
            if k in known:
                t = type(getattr(out, k))
                try:
                    setattr(out, k, t(v) if t is not bool else bool(v))
                except (TypeError, ValueError):
                    pass
        return out

    def to_dict(self):
        return asdict(self)


def config_path(board):
    fn = board.GetFileName()
    return os.path.join(os.path.dirname(fn), CONFIG_NAME) if fn else None


def load_settings(board):
    p = config_path(board)
    if p and os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return Settings.from_dict(json.load(f))
    return Settings()


def save_settings(board, s):
    p = config_path(board)
    if p:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(s.to_dict(), f, indent=2)
            f.write("\n")
    return p


def _split(text):
    return [t.strip() for t in (text or "").replace(";", ",").split(",") if t.strip()]


mm, FM = pcbnew.ToMM, pcbnew.FromMM
STRAT = pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS


def _ring(x, y, r, n=12):
    pts = [pcbnew.VECTOR2I(FM(x), FM(y))]
    for i in range(n):
        a = 2 * math.pi * i / n
        pts.append(pcbnew.VECTOR2I(FM(x + r * math.cos(a)), FM(y + r * math.sin(a))))
    return pts


def _all_in(poly, pts):
    return all(poly.Contains(p) for p in pts)


def _any_in(poly, pts):
    return any(poly.Contains(p) for p in pts)


def find_group(board, name):
    for g in board.Groups():
        if g.GetName() == name:
            return g
    return None


def remove_group(board, name):
    """Delete every item in the named group. Returns how many items were removed.

    The emptied group itself is kept and reused by the next run: removing a PCB_GROUP
    through the KiCad 10 Python bindings corrupts SWIG's type table (every later
    board.Tracks() comes back as a bare SwigPyObject).
    """
    g = find_group(board, name)
    if g is None:
        return 0
    items = list(g.GetItems())
    bulk = getattr(pcbnew, "REMOVE_MODE_BULK", None)
    for it in items:
        g.RemoveItem(it)
        if bulk is not None:
            board.RemoveNative(it, bulk)
        else:
            board.Remove(it)
    if bulk is not None:
        board.BuildConnectivity()
    return len(items)


def copper_layers(board):
    """Enabled copper layers, top to bottom."""
    ids = [pcbnew.F_Cu]
    for n in range(1, 31):
        lay = getattr(pcbnew, f"In{n}_Cu", None)
        if lay is not None:
            ids.append(lay)
    ids.append(pcbnew.B_Cu)
    return [l for l in ids if board.IsLayerEnabled(l)]


class _Index:
    """Spatial hash of inflated obstacle polygons."""
    CELL = 5.0

    def __init__(self):
        self.cells = collections.defaultdict(list)

    def add(self, poly, bb, grow):
        x0 = int((mm(bb.GetX()) - grow) // self.CELL)
        x1 = int((mm(bb.GetRight()) + grow) // self.CELL)
        y0 = int((mm(bb.GetY()) - grow) // self.CELL)
        y1 = int((mm(bb.GetBottom()) + grow) // self.CELL)
        for i in range(x0, x1 + 1):
            for j in range(y0, y1 + 1):
                self.cells[(i, j)].append(poly)

    def hit(self, x, y):
        pt = pcbnew.VECTOR2I(FM(x), FM(y))
        for p in self.cells.get((int(x // self.CELL), int(y // self.CELL)), ()):
            if p.Contains(pt):
                return True
        return False


def run(board, s, progress=None):
    """Place stitching vias on `board` per Settings `s`. Returns a report dict."""
    def step(msg):
        if progress:
            progress(msg)

    report = {"removed": 0, "placed": 0, "fence": 0, "rejected": collections.Counter()}
    net = board.FindNet(s.net)
    if net is None or net.GetNetCode() <= 0:
        raise ValueError(f"Net '{s.net}' is not on this board.")
    if s.pattern not in ("fill", "grid", "staggered"):
        raise ValueError(f"Unknown pattern '{s.pattern}'.")
    if s.pitch <= 0 or s.via_diameter <= s.via_drill:
        raise ValueError("Pitch must be > 0 and via diameter larger than its drill.")

    if s.replace_existing:
        report["removed"] = remove_group(board, s.group_name)

    if s.refill_zones:
        step("Filling zones")
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    R = s.via_diameter / 2
    cu = copper_layers(board)
    outer_layers = {pcbnew.F_Cu, pcbnew.B_Cu}
    lname = {l: board.GetLayerName(l) for l in cu}
    lid = {v: k for k, v in lname.items()}
    plane_layers = {lid[n] for n in _split(s.plane_layers) if n in lid}
    required = {lid[n] for n in _split(s.required_layers) if n in lid}
    plane_nets = set(_split(s.plane_nets))
    ko_pats = _split(s.keepout_nets)
    ko_fps = set(_split(s.keepout_footprints))

    def is_ko(netname):
        return any(fnmatch.fnmatchcase(netname, p) for p in ko_pats)

    # ---- obstacles ----
    step("Indexing tracks, pads and vias")
    idx = {l: _Index() for l in cu}
    ko_idx = _Index()
    holes = _Index()
    err = FM(0.005)

    def add(item, layers, clr):
        for l in layers:
            poly = pcbnew.SHAPE_POLY_SET()
            item.TransformShapeToPolygon(poly, l, FM(clr + R), err, pcbnew.ERROR_OUTSIDE)
            idx[l].add(poly, item.GetBoundingBox(), clr + R)
        if is_ko(item.GetNetname()):
            for l in layers[:1]:
                poly = pcbnew.SHAPE_POLY_SET()
                item.TransformShapeToPolygon(poly, l, FM(s.keepout_net_distance + R), FM(0.02), pcbnew.ERROR_OUTSIDE)
                ko_idx.add(poly, item.GetBoundingBox(), s.keepout_net_distance + R)

    existing = []
    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            p = t.GetPosition()
            existing.append((mm(p.x), mm(p.y)))
            add(t, cu, s.clear_via)
        else:
            add(t, [t.GetLayer()], s.clear_track)
    for f in board.GetFootprints():
        for pad in f.Pads():
            add(pad, [l for l in cu if pad.IsOnLayer(l)], s.clear_pad)
            if pad.HasHole():
                poly = pcbnew.SHAPE_POLY_SET()
                pad.TransformHoleToPolygon(poly, FM(s.clear_pad + R), err, pcbnew.ERROR_OUTSIDE)
                holes.add(poly, pad.GetBoundingBox(), s.clear_pad + R)

    # ---- pours ----
    step("Reading pours")
    own = {l: pcbnew.SHAPE_POLY_SET() for l in cu}
    other = {l: pcbnew.SHAPE_POLY_SET() for l in cu}
    plane = {l: pcbnew.SHAPE_POLY_SET() for l in plane_layers}
    no_via_areas = []
    for z in board.Zones():
        if z.GetIsRuleArea():
            if z.GetDoNotAllowVias():
                no_via_areas.append(pcbnew.SHAPE_POLY_SET(z.Outline()))
            continue
        zn = z.GetNetname()
        for l in cu:
            if not z.IsOnLayer(l):
                continue
            fp = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
            if zn == s.net:
                own[l].BooleanAdd(fp)
            else:
                other[l].BooleanAdd(fp)
                if l in plane and zn in plane_nets:
                    plane[l].BooleanAdd(fp)
            if zn != s.net and is_ko(zn):
                g = pcbnew.SHAPE_POLY_SET(fp)
                g.Inflate(FM(s.keepout_net_distance + R), STRAT, FM(0.05))
                ko_idx.add(g, z.GetBoundingBox(), s.keepout_net_distance + R)

    # ---- courtyards and keep-out footprints ----
    crt = _Index()
    for f in board.GetFootprints():
        if not len(list(f.Pads())):
            continue
        if s.avoid_courtyards:
            for side in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                c = f.GetCourtyard(side)
                if c.OutlineCount():
                    g = pcbnew.SHAPE_POLY_SET(c)
                    g.Inflate(FM(s.courtyard_margin + R), STRAT, FM(0.05))
                    crt.add(g, f.GetBoundingBox(False), s.courtyard_margin + R)
        if f.GetReference() in ko_fps:
            bb = f.GetBoundingBox(False)
            g = pcbnew.SHAPE_POLY_SET()
            g.NewOutline()
            for x, y in ((bb.GetX(), bb.GetY()), (bb.GetRight(), bb.GetY()),
                         (bb.GetRight(), bb.GetBottom()), (bb.GetX(), bb.GetBottom())):
                g.Append(x, y)
            g.Inflate(FM(s.keepout_fp_distance + R), STRAT, FM(0.05))
            crt.add(g, bb, s.keepout_fp_distance + R)

    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, False)

    rej = report["rejected"]

    def check(x, y):
        pt = pcbnew.VECTOR2I(FM(x), FM(y))
        if not _all_in(outline, _ring(x, y, R + s.edge_clearance)):
            return "board edge"
        if any(a.Contains(pt) for a in no_via_areas):
            return "rule area"
        if ko_idx.hit(x, y):
            return "keep-out net/footprint"
        if crt.hit(x, y):
            return "courtyard or keep-out footprint"
        if holes.hit(x, y) or any(idx[l].hit(x, y) for l in cu):
            return "too close to track/pad/via"
        inner = _ring(x, y, R + 0.25)
        outer = _ring(x, y, R + s.clear_track)
        n_own = 0
        for l in cu:
            if l in plane_layers:
                if plane_nets and not _all_in(plane[l], outer):
                    return "plane edge or split"
                continue
            if _all_in(own[l], inner):
                n_own += 1
            elif _any_in(other[l], outer):
                if l in outer_layers:
                    if s.protect_other_pours:
                        return "inside another net's pour"
                elif not _all_in(other[l], outer):
                    # inner layer: passing through another net's plane is normal, but only
                    # well inside it, never on its edge or across a split
                    return "plane edge or split"
        if any(not _all_in(own[l], inner) for l in required):
            return "not in pour on required layer"
        if n_own < s.min_net_layers:
            return "too few layers with pour"
        return None

    placed = []      # (x, y, is_fence)
    near = collections.defaultdict(list)
    cell = max(s.pitch, s.fence_pitch)

    def close_to_new(x, y, fence):
        ci, cj = int(x // cell), int(y // cell)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for px, py, pf in near[(i, j)]:
                    need = s.fence_pitch if (fence and pf) else s.pitch
                    if math.hypot(x - px, y - py) < need - 1e-6:
                        return True
        return False

    def accept(x, y, fence=False):
        if close_to_new(x, y, fence):
            return False
        why = check(x, y)
        if why:
            rej[why] += 1
            return False
        placed.append((x, y, fence))
        near[(int(x // cell), int(y // cell))].append((x, y, fence))
        return True

    # ---- fence along the board edge (outer outline and cutouts) ----
    if s.fence:
        step("Placing edge fence")
        path = pcbnew.SHAPE_POLY_SET(outline)
        path.Deflate(FM(s.fence_inset), STRAT, FM(0.02))
        chains = []
        for i in range(path.OutlineCount()):
            chains.append(path.COutline(i))
            for h in range(path.HoleCount(i)):
                chains.append(path.CHole(i, h))
        for ch in chains:
            n = ch.PointCount()
            pts = [(mm(ch.CPoint(k).x), mm(ch.CPoint(k).y)) for k in range(n)]
            if n < 2:
                continue
            pts.append(pts[0])
            carry = 0.0
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                seg = math.hypot(x1 - x0, y1 - y0)
                d = carry
                while d <= seg:
                    t = d / seg if seg else 0
                    if accept(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, fence=True):
                        d += s.fence_pitch
                    else:
                        d += min(0.25, s.fence_pitch / 4)
                carry = d - seg
        report["fence"] = sum(1 for p in placed if p[2])

    # ---- field pattern ----
    step("Placing vias")
    ebb = board.GetBoardEdgesBoundingBox()
    x_min, x_max = mm(ebb.GetX()), mm(ebb.GetRight())
    y_min, y_max = mm(ebb.GetY()), mm(ebb.GetBottom())
    if s.pattern == "fill":
        y = y_min
        while y <= y_max:
            x = x_min
            while x <= x_max:
                accept(x, y)
                x += s.scan_step
            y += s.scan_step
    else:
        dy = s.pitch * (math.sqrt(3) / 2 if s.pattern == "staggered" else 1.0)
        row = 0
        y = y_min
        while y <= y_max:
            x = x_min + (s.pitch / 2 if (s.pattern == "staggered" and row % 2) else 0)
            while x <= x_max:
                accept(x, y)
                x += s.pitch
            y += dy
            row += 1

    # ---- write vias ----
    step(f"Adding {len(placed)} vias")
    grp = find_group(board, s.group_name)
    if grp is None and placed:
        grp = pcbnew.PCB_GROUP(board)
        grp.SetName(s.group_name)
        board.Add(grp)
    for x, y, _ in placed:
        v = pcbnew.PCB_VIA(board)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetPosition(pcbnew.VECTOR2I(FM(x), FM(y)))
        try:
            v.SetWidth(FM(s.via_diameter))
        except TypeError:
            v.SetWidth(pcbnew.F_Cu, FM(s.via_diameter))
        v.SetDrill(FM(s.via_drill))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(net)
        board.Add(v)
        grp.AddItem(v)

    if s.refill_zones and placed:
        step("Refilling zones")
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    report["placed"] = len(placed)
    pos = [(x, y) for x, y, _ in placed]
    if len(pos) > 1:
        nn = []
        for i, (x, y) in enumerate(pos):
            nn.append(min(math.hypot(x - a, y - b) for j, (a, b) in enumerate(pos) if j != i))
        report["spacing_min"] = min(nn)
        report["spacing_median"] = sorted(nn)[len(nn) // 2]
    return report


def format_report(r, s):
    lines = [f"Placed {r['placed']} vias on {s.net} in group \"{s.group_name}\""
             + (f" ({r['fence']} on the edge fence)" if r.get("fence") else "") + "."]
    if r.get("removed"):
        lines.append(f"Removed {r['removed']} vias from the previous run.")
    if "spacing_min" in r:
        lines.append(f"Spacing between new vias: min {r['spacing_min']:.2f} mm, median {r['spacing_median']:.2f} mm.")
    if r["rejected"]:
        lines.append("Candidate spots skipped:")
        for k, n in r["rejected"].most_common():
            lines.append(f"  {k}: {n}")
    if r["placed"] == 0:
        lines.append("")
        lines.append(NO_FIT_HINT.get(r["rejected"].most_common(1)[0][0] if r["rejected"] else "", NO_FIT_HINT[""]).format(s=s))
    return "\n".join(lines)


# shown when nothing was placed, keyed by the most common reason
NO_FIT_HINT = {
    "too few layers with pour":
        "No spot has a {s.net} pour on at least {s.min_net_layers} layers. Stitching needs the net "
        "poured on two or more layers; check the zones, or lower the layer count.",
    "not in pour on required layer":
        "No spot is inside the {s.net} pour on every required layer ({s.required_layers}). "
        "Check those layer names and that their zones are filled.",
    "courtyard or keep-out footprint":
        "Part courtyards cover most of the board. Untick 'Stay out of part courtyards' or lower "
        "the courtyard margin if vias under parts are acceptable.",
    "too close to track/pad/via":
        "Routing leaves no room at these clearances. Try smaller clearances, a smaller via or a "
        "smaller search step.",
    "": "No spot passed every rule. The counts above show which rule blocked the most.",
}
