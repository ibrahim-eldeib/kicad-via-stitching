"""Live, to-scale drawings of the current settings, shown beside the dialog's form.

Two views, both in millimetres, with the board edge along the top of each:
  * Clearances: the new via with the board edge, a track, an existing via and a pad, each at
    exactly its clearance. Tinted bands with a dashed line mark where via copper may not go.
  * Pattern: a small sample board (edge, track, a part with its courtyard) with the same
    placement rules applied, so the pattern, spacing, fence and skipped areas update live.
"""
import math
import wx

# palette (KiCad-like layer colours on a dark canvas)
C_PANEL = wx.Colour(17, 21, 28)
C_CARD = wx.Colour(23, 28, 37)
C_CARD_EDGE = wx.Colour(46, 54, 66)
C_MASK_HI, C_MASK_LO = wx.Colour(28, 98, 64), wx.Colour(19, 72, 47)
C_OUTSIDE = wx.Colour(11, 14, 19)
C_EDGE = wx.Colour(240, 208, 72)
C_CU = wx.Colour(214, 76, 76)
C_CU_DK = wx.Colour(150, 44, 44)
C_BODY = wx.Colour(46, 50, 58)
C_BODY_HI = wx.Colour(70, 76, 88)
C_CRT = wx.Colour(230, 132, 230)
C_KEEP_FILL = wx.Colour(255, 122, 89, 46)
C_KEEP_LINE = wx.Colour(255, 140, 110, 230)
C_VIA_HI, C_VIA, C_VIA_DK = wx.Colour(255, 230, 160), wx.Colour(206, 126, 42), wx.Colour(112, 60, 14)
C_HOLE = wx.Colour(18, 14, 10)
C_OLD_HI, C_OLD = wx.Colour(196, 202, 210), wx.Colour(120, 126, 136)
C_FENCE = wx.Colour(80, 214, 232)
C_TEXT = wx.Colour(228, 233, 239)
C_MUTED = wx.Colour(146, 158, 172)
C_DIM = wx.Colour(125, 200, 255)
C_TAG_BG = wx.Colour(9, 12, 17, 215)
C_ERR_BG, C_ERR = wx.Colour(90, 28, 28), wx.Colour(255, 170, 160)


class _Map:
    """Maps a millimetre box into a pixel rectangle, keeping the aspect ratio, centred."""

    def __init__(self, rect, x0, y0, x1, y1, top=False):
        self.k = min(rect.width / max(1e-9, x1 - x0), rect.height / max(1e-9, y1 - y0))
        self.ox = rect.x + (rect.width - (x1 - x0) * self.k) / 2 - x0 * self.k
        if top:      # pin the box to the top; spare height goes below (more board, not more sky)
            self.oy = rect.y - y0 * self.k
        else:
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


def _fmt(v):
    return f"{v:g} mm"


class PreviewPanel(wx.Panel):
    def __init__(self, parent):
        super().__init__(parent, style=wx.BORDER_NONE)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize(self.FromDIP(wx.Size(400, 620)))
        self.s = None
        self.error = None
        self.Bind(wx.EVT_PAINT, self._paint)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def update(self, s, error=None):
        if s is not None:
            self.s = s
        self.error = error
        self.Refresh()

    # ------------------------------------------------------------------ primitives
    def d(self, v):
        """DIP length to pixels (float)."""
        return v * self.GetDPIScaleFactor()

    def _font(self, gc, pt, colour, bold=False):
        gc.SetFont(wx.Font(wx.FontInfo(pt).Bold(bold)), colour)

    def _tag(self, gc, x, y, text, fg, anchor="c", pt=8, bold=False):
        """Text on a small dark rounded tag. anchor: c, l (left edge at x), r (right edge at x)."""
        self._font(gc, pt, fg, bold)
        tw, th = gc.GetTextExtent(text)
        px, py = self.d(5), self.d(2)
        w, h = tw + 2 * px, th + 2 * py
        left = x - w / 2 if anchor == "c" else (x if anchor == "l" else x - w)
        top = y - h / 2
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_TAG_BG))
        gc.DrawRoundedRectangle(left, top, w, h, h / 2)
        gc.DrawText(text, left + px, top + py)
        return w, h

    def _dashed(self, colour, width=1.0):
        return wx.GraphicsPenInfo(colour).Width(self.d(width)).Style(wx.PENSTYLE_SHORT_DASH)

    def _keep_rect(self, gc, x, y, w, h, radius=0.0, lines=None):
        """Keep-out band: tint plus a dashed line on the sides where via copper may touch."""
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_KEEP_FILL))
        if radius > 0:
            gc.DrawRoundedRectangle(x, y, w, h, radius)
        else:
            gc.DrawRectangle(x, y, w, h)
        gc.SetPen(gc.CreatePen(self._dashed(C_KEEP_LINE)))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        if lines is None:
            if radius > 0:
                gc.DrawRoundedRectangle(x, y, w, h, radius)
            else:
                gc.DrawRectangle(x, y, w, h)
        else:
            for x0, y0, x1, y1 in lines:
                gc.StrokeLine(x0, y0, x1, y1)

    def _keep_circle(self, gc, cx, cy, rad):
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_KEEP_FILL))
        gc.DrawEllipse(cx - rad, cy - rad, 2 * rad, 2 * rad)
        gc.SetPen(gc.CreatePen(self._dashed(C_KEEP_LINE)))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.DrawEllipse(cx - rad, cy - rad, 2 * rad, 2 * rad)

    def _via(self, gc, cx, cy, rad, hole, ring=None, old=False):
        """A via in pixels: soft shadow, shaded annular ring, drill."""
        if rad >= 3:
            gc.SetPen(wx.TRANSPARENT_PEN)
            gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, 70)))
            gc.DrawEllipse(cx - rad + rad * 0.12, cy - rad + rad * 0.22, 2 * rad, 2 * rad)
        hi, lo, dk = (C_OLD_HI, C_OLD, wx.Colour(80, 86, 96)) if old else (C_VIA_HI, C_VIA, C_VIA_DK)
        gc.SetPen(wx.Pen(dk, max(1, int(round(self.d(1))))))
        gc.SetBrush(gc.CreateRadialGradientBrush(cx - rad * 0.35, cy - rad * 0.4, cx, cy, rad * 1.05, hi, lo))
        gc.DrawEllipse(cx - rad, cy - rad, 2 * rad, 2 * rad)
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_HOLE))
        gc.DrawEllipse(cx - hole, cy - hole, 2 * hole, 2 * hole)
        if ring is not None:
            g = self.d(2)
            gc.SetPen(wx.Pen(ring, max(1, int(round(self.d(1.6))))))
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.DrawEllipse(cx - rad - g, cy - rad - g, 2 * (rad + g), 2 * (rad + g))

    def _dim(self, gc, x0, y0, x1, y1, text, tag_at=None):
        """Dimension line with arrowheads, value on a tag (at tag_at or the midpoint)."""
        gc.SetPen(wx.Pen(C_DIM, max(1, int(round(self.d(1.2))))))
        L = math.hypot(x1 - x0, y1 - y0)
        if L >= self.d(4):
            gc.StrokeLine(x0, y0, x1, y1)
            ah = min(self.d(6), L / 2.5)
            for (ax, ay, bx, by) in ((x0, y0, x1, y1), (x1, y1, x0, y0)):
                a = math.atan2(by - ay, bx - ax)
                path = gc.CreatePath()
                path.MoveToPoint(ax, ay)
                path.AddLineToPoint(ax + ah * math.cos(a + 0.45), ay + ah * math.sin(a + 0.45))
                path.AddLineToPoint(ax + ah * math.cos(a - 0.45), ay + ah * math.sin(a - 0.45))
                path.CloseSubpath()
                gc.SetBrush(wx.Brush(C_DIM))
                gc.FillPath(path)
        tx, ty = tag_at if tag_at else ((x0 + x1) / 2, (y0 + y1) / 2)
        self._tag(gc, tx, ty, text, C_DIM)

    def _card(self, gc, rect, title, subtitle, draw=True):
        """Card frame with a title row. Returns the drawing rectangle inside it.
        draw=False only computes that rectangle."""
        r = self.d(8)
        pad = self.d(10)
        self._font(gc, 10, C_TEXT, bold=True)
        tw, th = gc.GetTextExtent(title)
        if draw:
            gc.SetPen(wx.Pen(C_CARD_EDGE, 1))
            gc.SetBrush(wx.Brush(C_CARD))
            gc.DrawRoundedRectangle(rect.x, rect.y, rect.width, rect.height, r)
            gc.DrawText(title, rect.x + pad, rect.y + pad - self.d(1))
            self._font(gc, 8, C_MUTED)
            room = rect.width - (pad + tw + self.d(8)) - pad
            while gc.GetTextExtent(subtitle)[0] > room and len(subtitle) > 8:
                subtitle = subtitle[:-2].rstrip() + "…" if not subtitle.endswith("…") else subtitle[:-3] + "…"
            sw, sh = gc.GetTextExtent(subtitle)
            gc.DrawText(subtitle, rect.x + pad + tw + self.d(8), rect.y + pad + (th - sh) / 2)
        head = pad + th + self.d(8)
        inner = self.d(8)
        return wx.Rect(int(rect.x + inner), int(rect.y + head), int(rect.width - 2 * inner), int(rect.height - head - inner))

    def _clip_round(self, gc, rect):
        gc.Clip(rect.x, rect.y, rect.width, rect.height)

    def _scale_bar(self, gc, m, area, right=False):
        mm = _nice(area.width * 0.25 / m.k)
        px = m.l(mm)
        self._font(gc, 8, C_TEXT)
        label_w = gc.GetTextExtent(_fmt(mm))[0] + self.d(16)
        x = area.GetRight() - self.d(8) - label_w - px if right else area.x + self.d(8)
        y = area.GetBottom() - self.d(10)
        gc.SetPen(wx.Pen(C_TEXT, max(1, int(round(self.d(1.5))))))
        gc.StrokeLine(x, y, x + px, y)
        gc.StrokeLine(x, y - self.d(4), x, y + self.d(1))
        gc.StrokeLine(x + px, y - self.d(4), x + px, y + self.d(1))
        self._tag(gc, x + px + self.d(6), y - self.d(2), _fmt(mm), C_TEXT, anchor="l")

    def _board(self, gc, m, x0, x1, y_edge, y1, y_top):
        """Outside strip above the edge, solder-mask board below it, the edge line."""
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_OUTSIDE))
        gc.DrawRectangle(m.x(x0), m.y(y_top), m.l(x1 - x0), m.l(y_edge - y_top))
        gc.SetBrush(gc.CreateLinearGradientBrush(0, m.y(y_edge), 0, m.y(y1), C_MASK_HI, C_MASK_LO))
        gc.DrawRectangle(m.x(x0), m.y(y_edge), m.l(x1 - x0), m.l(y1 - y_edge))
        gc.SetPen(wx.Pen(C_EDGE, max(1, int(round(self.d(2))))))
        gc.StrokeLine(m.x(x0), m.y(y_edge), m.x(x1), m.y(y_edge))

    # ------------------------------------------------------------------ paint
    def _ground(self):
        """The dialog's own background, so the panel blends in; the two cards stay dark."""
        parent = self.GetParent()
        bg = parent.GetBackgroundColour() if parent else wx.NullColour
        if not bg.IsOk():
            bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)
        return bg

    def _ground_is_light(self):
        c = self._ground()
        return (0.299 * c.Red() + 0.587 * c.Green() + 0.114 * c.Blue()) > 140

    def _paint(self, _):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(self._ground()))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        gc.SetAntialiasMode(wx.ANTIALIAS_DEFAULT)
        w, h = self.GetClientSize()
        if self.s is None or w < 50 or h < 100:
            return
        pad = int(self.d(8))
        legend_h = int(self.d(52))
        top_h = int((h - legend_h - 3 * pad) * 0.46)
        r1 = wx.Rect(pad, pad, w - 2 * pad, top_h)
        r2 = wx.Rect(pad, r1.GetBottom() + pad, w - 2 * pad, h - legend_h - top_h - 3 * pad)
        r3 = wx.Rect(pad, r2.GetBottom() + pad // 2, w - 2 * pad, legend_h)
        for fn, rect in ((self._clearances, r1), (self._pattern, r2)):
            gc.PushState()
            try:
                fn(gc, rect)
            except (ZeroDivisionError, ValueError, OverflowError):
                pass
            gc.PopState()
        if self.error:
            self._error(gc, r3)
        else:
            self._legend(gc, r3)

    def _error(self, gc, rect):
        r = self.d(8)
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_ERR_BG))
        gc.DrawRoundedRectangle(rect.x, rect.y + self.d(4), rect.width, rect.height - self.d(8), r)
        self._font(gc, 9, C_ERR, bold=True)
        msg = "Preview paused: " + self.error
        while gc.GetTextExtent(msg)[0] > rect.width - self.d(20) and len(msg) > 10:
            msg = msg[:-2]
        th = gc.GetTextExtent(msg)[1]
        gc.DrawText(msg, rect.x + self.d(10), rect.y + (rect.height - th) / 2)

    def _legend(self, gc, rect):
        items = [
            ("new via", lambda x, y: self._via(gc, x, y, self.d(5), self.d(2.2))),
            ("fence via", lambda x, y: self._via(gc, x, y, self.d(5), self.d(2.2), ring=C_FENCE)),
            ("existing via", lambda x, y: self._via(gc, x, y, self.d(5), self.d(2.2), old=True)),
            ("copper", lambda x, y: self._swatch(gc, x, y, C_CU)),
            ("keep-out", lambda x, y: self._keep_rect(gc, x - self.d(6), y - self.d(5), self.d(12), self.d(10))),
            ("courtyard", lambda x, y: self._crt_swatch(gc, x, y)),
            ("board edge", lambda x, y: self._edge_swatch(gc, x, y)),
        ]
        # the legend sits on the dialog's background, so its text follows that, not the cards
        text = wx.Colour(70, 76, 86) if self._ground_is_light() else C_MUTED
        self._font(gc, 8, text)
        x, y = rect.x + self.d(10), rect.y + self.d(14)
        row_h = self.d(20)
        for label, swatch in items:
            tw, th = gc.GetTextExtent(label)
            need = self.d(18) + tw + self.d(14)
            if x + need > rect.GetRight():
                x, y = rect.x + self.d(10), y + row_h
            swatch(x + self.d(6), y)
            self._font(gc, 8, text)
            gc.DrawText(label, x + self.d(16), y - th / 2)
            x += need

    def _swatch(self, gc, x, y, colour):
        gc.SetPen(wx.Pen(C_CU_DK, 1))
        gc.SetBrush(wx.Brush(colour))
        gc.DrawRoundedRectangle(x - self.d(6), y - self.d(5), self.d(12), self.d(10), self.d(2))

    def _crt_swatch(self, gc, x, y):
        gc.SetPen(gc.CreatePen(self._dashed(C_CRT)))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.DrawRectangle(x - self.d(6), y - self.d(5), self.d(12), self.d(10))

    def _edge_swatch(self, gc, x, y):
        # a darker yellow on a light background, where the bright one would vanish
        col = wx.Colour(200, 160, 20) if self._ground_is_light() else C_EDGE
        gc.SetPen(wx.Pen(col, max(1, int(round(self.d(2))))))
        gc.StrokeLine(x - self.d(7), y, x + self.d(7), y)

    # ------------------------------------------------------------------ view 1: clearances
    def _clearances(self, gc, rect):
        s = self.s
        area = self._card(gc, rect, "Clearances", f"to scale · new via {s.via_diameter:g} / {s.via_drill:g} mm")
        self._clip_round(gc, area)
        R, r = s.via_diameter / 2, s.via_drill / 2
        ct, cp, cv, ce = s.clear_track, s.clear_pad, s.clear_via, s.edge_clearance
        tw, pw, ph = 0.25, 1.3, 0.75
        ye = -(R + ce)                     # board edge (top)
        xt = -(R + ct + tw / 2)            # track centre line (left)
        xo = 2 * R + cv                    # existing via centre (right)
        yp = R + cp + ph / 2               # pad centre (below)
        x0 = xt - tw / 2 - ct - 0.45 * max(1.0, R * 2)
        x1 = xo + R + cv + 0.45 * max(1.0, R * 2)
        y_top = ye - max(0.45, 0.12 * (x1 - x0))
        y1 = yp + ph / 2 + cp + 0.35 * max(1.0, R * 2)
        m = _Map(area, x0, y_top, x1, y1, top=True)
        # extend the scene to the whole card width/height so nothing looks clipped
        X0, X1 = (area.x - m.ox) / m.k, (area.GetRight() + 1 - m.ox) / m.k
        Y1 = (area.GetBottom() + 1 - m.oy) / m.k
        Ytop = min(y_top, (area.y - m.oy) / m.k)
        self._board(gc, m, X0, X1, ye, Y1, Ytop)

        # keep-out bands (dashed line = where the new via's copper may touch)
        bx0, bx1 = m.x(xt - tw / 2 - ct), m.x(xt + tw / 2 + ct)
        self._keep_rect(gc, bx0, m.y(ye), bx1 - bx0, m.y(Y1) - m.y(ye),
                        lines=[(bx0, m.y(ye), bx0, m.y(Y1)), (bx1, m.y(ye), bx1, m.y(Y1))])
        self._keep_rect(gc, m.x(X0), m.y(ye), m.l(X1 - X0), m.l(ce),
                        lines=[(m.x(X0), m.y(ye + ce), m.x(X1), m.y(ye + ce))])
        self._keep_circle(gc, m.x(xo), m.y(0), m.l(R + cv))
        self._keep_rect(gc, m.x(-pw / 2 - cp), m.y(yp - ph / 2 - cp), m.l(pw + 2 * cp), m.l(ph + 2 * cp),
                        radius=max(m.l(cp), 1.0))

        # obstacles
        gc.SetPen(wx.Pen(C_CU_DK, 1))
        gc.SetBrush(wx.Brush(C_CU))
        gc.DrawRectangle(m.x(xt - tw / 2), m.y(ye), m.l(tw), m.y(Y1) - m.y(ye))
        gc.DrawRoundedRectangle(m.x(-pw / 2), m.y(yp - ph / 2), m.l(pw), m.l(ph), m.l(0.12))
        self._via(gc, m.x(xo), m.y(0), m.l(R), m.l(r), old=True)
        gc.SetPen(wx.Pen(C_EDGE, max(1, int(round(self.d(2))))))
        gc.StrokeLine(m.x(X0), m.y(ye), m.x(X1), m.y(ye))

        # the new via, with a soft highlight halo
        halo = m.l(R) + self.d(5)
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(gc.CreateRadialGradientBrush(m.x(0), m.y(0), m.x(0), m.y(0), halo,
                                                 wx.Colour(255, 220, 140, 90), wx.Colour(255, 220, 140, 0)))
        gc.DrawEllipse(m.x(0) - halo, m.y(0) - halo, 2 * halo, 2 * halo)
        self._via(gc, m.x(0), m.y(0), m.l(R), m.l(r))

        # dimensions
        off = self.d(14)
        self._dim(gc, m.x(xt + tw / 2), m.y(0), m.x(-R), m.y(0), _fmt(ct),
                  tag_at=((m.x(xt + tw / 2) + m.x(-R)) / 2, m.y(0) + off))
        self._dim(gc, m.x(R), m.y(0), m.x(xo - R), m.y(0), _fmt(cv),
                  tag_at=((m.x(R) + m.x(xo - R)) / 2, m.y(0) + off))
        self._dim(gc, m.x(0), m.y(-R), m.x(0), m.y(ye), _fmt(ce),
                  tag_at=(m.x(0) + self.d(30), (m.y(-R) + m.y(ye)) / 2))
        self._dim(gc, m.x(0), m.y(R), m.x(0), m.y(yp - ph / 2), _fmt(cp),
                  tag_at=(m.x(0) + self.d(30), (m.y(R) + m.y(yp - ph / 2)) / 2))

        # names
        self._tag(gc, m.x(X0) + self.d(6), (m.y(Ytop) + m.y(ye)) / 2, "outside the board", C_MUTED, anchor="l")
        self._tag(gc, m.x(xt), m.y(Y1) - self.d(12), "track", C_MUTED)
        self._tag(gc, m.x(xo), m.y(R) + self.d(14), "existing via", C_MUTED)
        self._tag(gc, m.x(pw / 2) + self.d(6), m.y(yp), "pad", C_MUTED, anchor="l")
        gc.ResetClip()
        self._scale_bar(gc, m, area, right=True)

    # ------------------------------------------------------------------ view 2: pattern
    def _pattern(self, gc, rect):
        s = self.s
        names = {"fill": "fill", "staggered": "staggered grid", "grid": "square grid"}
        area = self._card(gc, rect, "Pattern preview", "", draw=False)
        R, r, p = s.via_diameter / 2, s.via_drill / 2, s.pitch
        # scale the sample with the settings, so it always holds a few dozen vias (fast to redraw)
        W = min(max(7.0 * p, 8 * s.via_diameter, 3 * (s.fence_inset + s.edge_clearance)), 80.0)
        out = 0.09 * W                                    # strip outside the board, above the edge
        H = max(0.5 * W, min(1.4 * W, W * area.height / max(1, area.width) - out))
        m = _Map(area, 0, -out, W, H, top=True)
        X0, X1 = (area.x - m.ox) / m.k, (area.GetRight() + 1 - m.ox) / m.k
        Ytop, Y1 = (area.y - m.oy) / m.k, (area.GetBottom() + 1 - m.oy) / m.k

        # sample scene, board edge along y = 0
        cx0, cy0, cx1, cy1 = 0.58 * W, 0.50 * H, 0.92 * W, 0.90 * H     # courtyard
        ty, tx1, tw = 0.30 * H, 0.74 * W, 0.25                           # track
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
                x += s.fence_pitch if accept(x, s.fence_inset, True) else min(0.25, s.fence_pitch / 4)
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

        n_f = sum(1 for _, _, f in placed if f)
        summary = f"{len(placed) - n_f} vias" + (f" + {n_f} fence" if n_f else "")
        self._card(gc, rect, "Pattern preview",
                   f"{names.get(s.pattern, s.pattern)} · {summary} on a {W:.0f} × {H:.0f} mm sample")
        self._clip_round(gc, area)
        self._board(gc, m, X0, X1, 0, Y1, Ytop)

        # keep-out bands
        self._keep_rect(gc, m.x(X0), m.y(0), m.l(X1 - X0), m.l(s.edge_clearance),
                        lines=[(m.x(X0), m.y(s.edge_clearance), m.x(X1), m.y(s.edge_clearance))])
        kt0, kt1 = ty - tw / 2 - s.clear_track, ty + tw / 2 + s.clear_track
        self._keep_rect(gc, m.x(X0), m.y(kt0), m.x(tx1 + s.clear_track) - m.x(X0), m.l(kt1 - kt0),
                        radius=max(1.0, m.l(s.clear_track)))
        if mg is not None:
            self._keep_rect(gc, m.x(cx0 - mg), m.y(cy0 - mg), m.l(cx1 - cx0 + 2 * mg), m.l(cy1 - cy0 + 2 * mg),
                            radius=max(1.0, m.l(mg)))

        # track
        gc.SetPen(wx.Pen(C_CU_DK, 1))
        gc.SetBrush(wx.Brush(C_CU))
        gc.DrawRoundedRectangle(m.x(X0), m.y(ty - tw / 2), m.x(tx1) - m.x(X0), m.l(tw), m.l(tw / 2))

        # the part: body with pins down both sides, courtyard around it
        inset = min(0.6, 0.14 * (cx1 - cx0))
        bx0, by0, bx1, by1 = cx0 + inset, cy0 + inset, cx1 - inset, cy1 - inset
        pin_l = min(0.5, 0.12 * (bx1 - bx0))
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(C_CU))
        n = max(2, min(6, int((by1 - by0) / max(0.4, 0.17 * (by1 - by0)))))
        pitch_pin = (by1 - by0) / n
        for i in range(n):
            yc = by0 + pitch_pin * (i + 0.5)
            hgt = pitch_pin * 0.55
            gc.DrawRectangle(m.x(bx0 - pin_l * 0.2), m.y(yc - hgt / 2), m.l(pin_l), m.l(hgt))
            gc.DrawRectangle(m.x(bx1 - pin_l * 0.8), m.y(yc - hgt / 2), m.l(pin_l), m.l(hgt))
        gc.SetPen(wx.Pen(C_BODY_HI, 1))
        gc.SetBrush(gc.CreateLinearGradientBrush(0, m.y(by0), 0, m.y(by1), C_BODY_HI, C_BODY))
        gc.DrawRoundedRectangle(m.x(bx0 + pin_l * 0.6), m.y(by0), m.l(bx1 - bx0 - 1.2 * pin_l), m.l(by1 - by0), m.l(0.15))
        gc.SetBrush(wx.Brush(wx.Colour(30, 34, 40)))
        dot = m.l(min(0.3, 0.06 * (bx1 - bx0)))
        gc.DrawEllipse(m.x(bx0 + pin_l * 0.6) + dot, m.y(by0) + dot, dot, dot)
        gc.SetPen(gc.CreatePen(self._dashed(C_CRT)))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        gc.DrawRectangle(m.x(cx0), m.y(cy0), m.l(cx1 - cx0), m.l(cy1 - cy0))

        # edge line on top of the bands
        gc.SetPen(wx.Pen(C_EDGE, max(1, int(round(self.d(2))))))
        gc.StrokeLine(m.x(X0), m.y(0), m.x(X1), m.y(0))

        for (x, y, f) in placed:
            self._via(gc, m.x(x), m.y(y), m.l(R), m.l(r), ring=C_FENCE if f else None)

        # spacing dimension: the closest pair of field vias, preferring the upper-left area
        field = [(x, y) for x, y, f in placed if not f]
        best = None
        for i in range(len(field)):
            for j in range(i + 1, len(field)):
                a, b = field[i], field[j]
                dd = math.hypot(a[0] - b[0], a[1] - b[1])
                score = dd + 0.02 * (a[0] + a[1])
                if best is None or score < best[0]:
                    best = (score, a, b, dd)
        if best:
            _, a, b, dd = best
            lift = m.l(R) + self.d(9)
            ax, ay, bx, by = m.x(a[0]), m.y(a[1]), m.x(b[0]), m.y(b[1])
            ang = math.atan2(by - ay, bx - ax)
            nx, ny = math.sin(ang), -math.cos(ang)          # perpendicular, pointing "up"
            if ny > 0:
                nx, ny = -nx, -ny
            sx, sy, ex, ey = ax + nx * lift, ay + ny * lift, bx + nx * lift, by + ny * lift
            self._dim(gc, sx, sy, ex, ey, f"≥ {_fmt(p)}",
                      tag_at=((sx + ex) / 2 + nx * self.d(11), (sy + ey) / 2 + ny * self.d(11)))

        # names
        self._tag(gc, m.x(X0) + self.d(6), (m.y(Ytop) + m.y(0)) / 2, "outside the board", C_MUTED, anchor="l")
        self._tag(gc, m.x(min(tx1, W * 0.4)) * 0.5 + m.x(X0) * 0.5, m.y(ty), "track", C_MUTED)
        # on the courtyard's top edge: inside its keep-out band, where no via can be
        self._tag(gc, m.x((cx0 + cx1) / 2), m.y(cy0),
                  "courtyard" + ("" if mg is not None else " (ignored)"), C_CRT)
        gc.ResetClip()
        self._scale_bar(gc, m, area)
