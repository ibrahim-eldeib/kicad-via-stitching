"""Live, to-scale drawings of the current settings, shown beside the dialog's form.

Two views, both in millimetres:
  * Clearances: a new via with a track, the board edge, an existing via and a pad, each placed
    exactly at its clearance; shaded bands are where the new via's copper may not go.
  * Pattern: a small sample board (edge, track, part with courtyard) with the same placement
    rules applied, so the pattern, spacing, fence and skipped areas update as you type.
"""
import math
import wx

C_BG = wx.Colour(15, 22, 30)
C_BOARD = wx.Colour(20, 56, 40)
C_OUTSIDE = wx.Colour(10, 14, 20)
C_EDGE = wx.Colour(232, 200, 64)          # KiCad Edge.Cuts yellow
C_CU = wx.Colour(206, 64, 64)             # tracks and pads, KiCad F.Cu red
C_CRT = wx.Colour(214, 120, 214)          # courtyard
C_BODY = wx.Colour(70, 78, 90)
C_KEEP = wx.Colour(255, 96, 96, 70)       # keep-out band
C_VIA_HI, C_VIA = wx.Colour(255, 226, 150), wx.Colour(204, 122, 38)
C_VIA_EDGE = wx.Colour(120, 64, 14)
C_HOLE = wx.Colour(20, 16, 12)
C_OLD = wx.Colour(150, 156, 164)
C_FENCE = wx.Colour(90, 210, 230)
C_TEXT = wx.Colour(222, 228, 234)
C_MUTED = wx.Colour(140, 152, 164)
C_DIM = wx.Colour(120, 196, 255)
C_ERR = wx.Colour(255, 120, 110)


class _Map:
    """Maps a millimetre box into a pixel rectangle, keeping the aspect ratio."""

    def __init__(self, rect, x0, y0, x1, y1):
        self.k = min(rect.width / (x1 - x0), rect.height / (y1 - y0))
        self.ox = rect.x + (rect.width - (x1 - x0) * self.k) / 2 - x0 * self.k
        self.oy = rect.y + (rect.height - (y1 - y0) * self.k) / 2 - y0 * self.k

    def x(self, v):
        return self.ox + v * self.k

    def y(self, v):
        return self.oy + v * self.k

    def l(self, v):
        return v * self.k


def _nice(v):
    """Largest 1-2-5 step not above v."""
    if v <= 0:
        return 1
    e = 10 ** math.floor(math.log10(v))
    for m in (5, 2, 1):
        if m * e <= v:
            return m * e
    return e


class PreviewPanel(wx.Panel):
    def __init__(self, parent):
        super().__init__(parent, style=wx.BORDER_NONE)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize(self.FromDIP(wx.Size(380, 600)))
        self.s = None
        self.error = None
        self.counts = None
        self.Bind(wx.EVT_PAINT, self._paint)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def update(self, s, error=None):
        if s is not None:
            self.s = s
        self.error = error
        self.Refresh()

    # ---------------------------------------------------------------- drawing helpers
    def _font(self, gc, pt, colour, bold=False):
        f = wx.Font(wx.FontInfo(pt).Bold(bold))
        gc.SetFont(f, colour)

    def _via(self, gc, m, x, y, R, r, ring=None):
        gc.SetPen(wx.Pen(C_VIA_EDGE, 1))
        gc.SetBrush(gc.CreateRadialGradientBrush(m.x(x) - m.l(R) / 3, m.y(y) - m.l(R) / 3,
                                                 m.x(x), m.y(y), m.l(R), C_VIA_HI, C_VIA))
        gc.DrawEllipse(m.x(x - R), m.y(y - R), m.l(2 * R), m.l(2 * R))
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_HOLE))
        gc.DrawEllipse(m.x(x - r), m.y(y - r), m.l(2 * r), m.l(2 * r))
        if ring:
            gc.SetPen(wx.Pen(ring, 2))
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.DrawEllipse(m.x(x - R) - 2, m.y(y - R) - 2, m.l(2 * R) + 4, m.l(2 * R) + 4)

    def _dim(self, gc, x0, y0, x1, y1, text, side=1):
        """Dimension line between two pixel points with a label beside its middle."""
        gc.SetPen(wx.Pen(C_DIM, 1))
        gc.StrokeLine(x0, y0, x1, y1)
        for (ax, ay, bx, by) in ((x0, y0, x1, y1), (x1, y1, x0, y0)):
            a = math.atan2(by - ay, bx - ax)
            for da in (0.5, -0.5):
                gc.StrokeLine(ax, ay, ax + 6 * math.cos(a + da), ay + 6 * math.sin(a + da))
        self._font(gc, 8, C_DIM)
        tw, th = gc.GetTextExtent(text)
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if abs(x1 - x0) >= abs(y1 - y0):        # horizontal: label above or below
            gc.DrawText(text, mx - tw / 2, my - th - 3 if side > 0 else my + 3)
        else:                                  # vertical: label to the side
            gc.DrawText(text, mx + 5 if side > 0 else mx - tw - 5, my - th / 2)

    def _title(self, gc, rect, text, note):
        self._font(gc, 9, C_TEXT, bold=True)
        gc.DrawText(text, rect.x, rect.y)
        tw, th = gc.GetTextExtent(text)
        self._font(gc, 8, C_MUTED)
        gc.DrawText(note, rect.x + tw + 8, rect.y + 1)
        return int(math.ceil(th)) + 6

    def _scale_bar(self, gc, m, rect):
        mm = _nice(rect.width * 0.28 / m.k)
        px = m.l(mm)
        x, y = rect.x + 4, rect.GetBottom() - 6
        gc.SetPen(wx.Pen(C_TEXT, 2))
        gc.StrokeLine(x, y, x + px, y)
        gc.StrokeLine(x, y - 4, x, y + 1)
        gc.StrokeLine(x + px, y - 4, x + px, y + 1)
        self._font(gc, 8, C_TEXT)
        label = f"{mm:g} mm"
        gc.DrawText(label, x + px + 6, y - gc.GetTextExtent(label)[1] + 2)

    # ---------------------------------------------------------------- paint
    def _paint(self, _):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(C_BG))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetClientSize()
        pad = self.FromDIP(10)
        if self.s is None:
            return
        split = int(h * 0.44)
        try:
            self._clearances(gc, wx.Rect(pad, pad, w - 2 * pad, split - pad))
            self._pattern(gc, wx.Rect(pad, split + pad, w - 2 * pad, h - split - 2 * pad - (24 if self.error else 0)))
        except (ZeroDivisionError, ValueError, OverflowError):
            pass
        if self.error:
            self._font(gc, 9, C_ERR, bold=True)
            gc.DrawText("Preview paused: " + self.error, pad, h - pad - 16)

    # ---------------------------------------------------------------- view 1
    def _clearances(self, gc, rect):
        s = self.s
        top = self._title(gc, rect, "Clearances", "to scale · shaded = keep-out")
        area = wx.Rect(rect.x, rect.y + top, rect.width, rect.height - top - 18)
        R, r = s.via_diameter / 2, s.via_drill / 2
        ct, cp, cv, ce = s.clear_track, s.clear_pad, s.clear_via, s.edge_clearance
        tw, pw, ph = 0.25, 1.2, 0.8
        xt = -(R + ct + tw / 2)                    # track centre line
        xe = R + ce                                # board edge
        yo = -(2 * R + cv)                         # existing via centre
        yp = R + cp + ph / 2                       # pad centre
        x0, x1 = xt - tw / 2 - ct - 0.5, xe + max(0.8, 0.35 * (xe - xt))
        y0, y1 = yo - R - cv - 0.3, yp + ph / 2 + cp + 0.3
        m = _Map(area, x0, y0, x1, y1)

        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_BOARD))
        gc.DrawRectangle(m.x(x0), m.y(y0), m.l(xe - x0), m.l(y1 - y0))
        gc.SetBrush(wx.Brush(C_OUTSIDE))
        gc.DrawRectangle(m.x(xe), m.y(y0), m.l(x1 - xe), m.l(y1 - y0))

        # keep-out bands
        gc.SetBrush(wx.Brush(C_KEEP))
        gc.DrawRectangle(m.x(xt - tw / 2 - ct), m.y(y0), m.l(tw + 2 * ct), m.l(y1 - y0))
        gc.DrawRectangle(m.x(xe - ce), m.y(y0), m.l(ce), m.l(y1 - y0))
        gc.DrawEllipse(m.x(-R - cv), m.y(yo - R - cv), m.l(2 * (R + cv)), m.l(2 * (R + cv)))
        gc.DrawRoundedRectangle(m.x(-pw / 2 - cp), m.y(yp - ph / 2 - cp), m.l(pw + 2 * cp), m.l(ph + 2 * cp), m.l(cp))

        # obstacles
        gc.SetBrush(wx.Brush(C_CU))
        gc.DrawRectangle(m.x(xt - tw / 2), m.y(y0), m.l(tw), m.l(y1 - y0))
        gc.DrawRoundedRectangle(m.x(-pw / 2), m.y(yp - ph / 2), m.l(pw), m.l(ph), m.l(0.1))
        gc.SetPen(wx.Pen(C_EDGE, 2))
        gc.StrokeLine(m.x(xe), m.y(y0), m.x(xe), m.y(y1))
        gc.SetPen(wx.Pen(wx.Colour(90, 96, 104), 1))
        gc.SetBrush(wx.Brush(C_OLD))
        gc.DrawEllipse(m.x(-R), m.y(yo - R), m.l(2 * R), m.l(2 * R))
        gc.SetBrush(wx.Brush(C_HOLE))
        gc.DrawEllipse(m.x(-r), m.y(yo - r), m.l(2 * r), m.l(2 * r))

        # the new via
        self._via(gc, m, 0, 0, R, r)

        # labels
        self._font(gc, 8, C_MUTED)
        gc.DrawText("track", m.x(xt) + 4, m.y(y0) + 2)
        gc.DrawText("edge", m.x(xe) + 4, m.y(y0) + 2)
        gc.DrawText("existing via", m.x(R) + 6, m.y(yo) - 7)
        gc.DrawText("pad", m.x(pw / 2) + 6, m.y(yp) - 7)
        gc.DrawText(f"new via {s.via_diameter:g}/{s.via_drill:g}", m.x(R) + 6, m.y(0) + 2)

        # gaps
        self._dim(gc, m.x(xt + tw / 2), m.y(0), m.x(-R), m.y(0), f"{ct:g}", side=1)
        self._dim(gc, m.x(R), m.y(-R * 0.55), m.x(xe), m.y(-R * 0.55), f"{ce:g}", side=1)
        self._dim(gc, m.x(-R * 0.15), m.y(yo + R), m.x(-R * 0.15), m.y(-R), f"{cv:g}", side=-1)
        self._dim(gc, m.x(-R * 0.15), m.y(R), m.x(-R * 0.15), m.y(yp - ph / 2), f"{cp:g}", side=-1)
        self._scale_bar(gc, m, rect)

    # ---------------------------------------------------------------- view 2
    def _pattern(self, gc, rect):
        s = self.s
        top = self._title(gc, rect, "Pattern preview", f"sample board · {s.pattern}")
        area = wx.Rect(rect.x, rect.y + top, rect.width, rect.height - top - 18)
        R, r, p = s.via_diameter / 2, s.via_drill / 2, s.pitch
        # scale the sample with the settings, so it always holds a few dozen vias (fast to redraw)
        W = min(max(7.0 * p, 8 * s.via_diameter, 3 * (s.fence_inset + s.edge_clearance)), 80.0)
        H = W * max(0.55, min(0.9, area.height / max(1, area.width)))
        m = _Map(area, 0, -0.08 * H, W, H)

        # sample scene, board edge along y = 0
        cx0, cy0, cx1, cy1 = 0.60 * W, 0.50 * H, 0.94 * W, 0.92 * H        # courtyard
        ty, tx1, tw = 0.30 * H, 0.75 * W, 0.25                             # track
        mg = s.courtyard_margin if s.avoid_courtyards else None

        def ok(x, y):
            if x < R or x > W - R or y > H - R:
                return False
            if y - R < s.edge_clearance:
                return False
            if mg is not None and cx0 - mg - R < x < cx1 + mg + R and cy0 - mg - R < y < cy1 + mg + R:
                return False
            if x < tx1 + R + s.clear_track and abs(y - ty) < tw / 2 + s.clear_track + R:
                return False
            return True

        placed = []
        fence_pts = []

        def far(x, y, fence):
            for (px, py, pf) in placed:
                need = s.fence_pitch if (fence and pf) else p
                if (x - px) ** 2 + (y - py) ** 2 < (need - 1e-9) ** 2:
                    return False
            return True

        def accept(x, y, fence=False):
            if ok(x, y) and far(x, y, fence):
                placed.append((x, y, fence))
                return True
            return False

        if s.fence and s.fence_pitch > 0:
            x = R
            while x <= W - R:
                if accept(x, s.fence_inset, True):
                    fence_pts.append((x, s.fence_inset))
                    x += s.fence_pitch
                else:
                    x += min(0.25, s.fence_pitch / 4)
        if s.pattern == "fill":
            step = max(s.scan_step, p / 8, 0.05)
            y = R
            while y <= H:
                x = R
                while x <= W:
                    accept(x, y)
                    x += step
                y += step
        else:
            dy = p * (math.sqrt(3) / 2 if s.pattern == "staggered" else 1.0)
            row, y = 0, R
            while y <= H:
                x = R + (p / 2 if s.pattern == "staggered" and row % 2 else 0)
                while x <= W:
                    accept(x, y)
                    x += p
                y += dy
                row += 1

        # board and outside
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_OUTSIDE))
        gc.DrawRectangle(m.x(0), m.y(-0.08 * H), m.l(W), m.l(0.08 * H))
        gc.SetBrush(wx.Brush(C_BOARD))
        gc.DrawRectangle(m.x(0), m.y(0), m.l(W), m.l(H))

        # keep-out bands
        gc.SetBrush(wx.Brush(C_KEEP))
        gc.DrawRectangle(m.x(0), m.y(0), m.l(W), m.l(s.edge_clearance))
        gc.DrawRectangle(m.x(0), m.y(ty - tw / 2 - s.clear_track), m.l(tx1 + s.clear_track), m.l(tw + 2 * s.clear_track))
        if mg is not None:
            gc.DrawRectangle(m.x(cx0 - mg), m.y(cy0 - mg), m.l(cx1 - cx0 + 2 * mg), m.l(cy1 - cy0 + 2 * mg))

        # track, part, courtyard, edge
        gc.SetBrush(wx.Brush(C_CU))
        gc.DrawRectangle(m.x(0), m.y(ty - tw / 2), m.l(tx1), m.l(tw))
        inset = min(0.4, 0.15 * (cx1 - cx0))
        gc.SetBrush(wx.Brush(C_BODY))
        gc.DrawRectangle(m.x(cx0 + inset), m.y(cy0 + inset), m.l(cx1 - cx0 - 2 * inset), m.l(cy1 - cy0 - 2 * inset))
        gc.SetPen(gc.CreatePen(wx.GraphicsPenInfo(C_CRT).Width(1).Style(wx.PENSTYLE_SHORT_DASH)))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.DrawRectangle(m.x(cx0), m.y(cy0), m.l(cx1 - cx0), m.l(cy1 - cy0))
        gc.SetPen(wx.Pen(C_EDGE, 2))
        gc.StrokeLine(m.x(0), m.y(0), m.x(W), m.y(0))

        for (x, y, f) in placed:
            self._via(gc, m, x, y, R, r, ring=C_FENCE if f else None)

        # labels
        self._font(gc, 8, C_MUTED)
        gc.DrawText("board edge", m.x(0) + 2, m.y(-0.08 * H) + 1)
        gc.DrawText("courtyard" + ("" if mg is not None else " (ignored)"), m.x(cx0) + 3, m.y(cy0) + 2)
        gc.DrawText("track", m.x(0) + 2, m.y(ty + tw / 2) + 2)

        # spacing dimension between the closest pair of field vias
        field = [(x, y) for x, y, f in placed if not f]
        best = None
        for i in range(len(field)):
            for j in range(i + 1, len(field)):
                d = math.hypot(field[i][0] - field[j][0], field[i][1] - field[j][1])
                if best is None or d < best[0]:
                    best = (d, field[i], field[j])
        if best:
            (_, a, b) = best
            self._dim(gc, m.x(a[0]), m.y(a[1]) - m.l(R) - 4, m.x(b[0]), m.y(b[1]) - m.l(R) - 4,
                      f"≥ {p:g} mm", side=1)

        n_f = len(fence_pts)
        summary = f"{len(placed) - n_f} vias" + (f" + {n_f} fence" if n_f else "") + " on this sample"
        self._font(gc, 8, C_TEXT)
        tw_, _ = gc.GetTextExtent(summary)
        gc.DrawText(summary, rect.GetRight() - tw_, rect.GetBottom() - 14)
        self._scale_bar(gc, m, rect)
