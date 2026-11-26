"""Draws the plugin's toolbar icons. Run with KiCad's Python (it has wx):

  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/make_icon.py

Design: one large copper via inside a dashed "stitch" ring, with a green + badge (add vias).
Writes plugins/icon.png and plugins/icon_dark.png (24 x 24 toolbar icons, light and dark
themes) and resources/icon.png (64 x 64, shown by the Plugin and Content Manager). Drawn at
192 px and scaled down so edges stay smooth.
"""
import os
import wx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 192                      # drawing size; the icon is S / 8 = 24 px

COPPER_HI, COPPER, COPPER_DK = wx.Colour(255, 226, 150), wx.Colour(204, 122, 38), wx.Colour(118, 62, 12)
HOLE = wx.Colour(26, 20, 14)
GREEN_HI, GREEN_LO = wx.Colour(52, 168, 98), wx.Colour(20, 104, 58)


def draw(path, dark, size=24):
    bmp = wx.Bitmap(S, S, 32)
    bmp.UseAlpha()
    dc = wx.MemoryDC(bmp)
    dc.SetBackground(wx.Brush(wx.Colour(0, 0, 0, 0)))
    dc.Clear()
    gc = wx.GraphicsContext.Create(dc)
    gc.SetAntialiasMode(wx.ANTIALIAS_DEFAULT)

    cx = cy = 84

    # dashed stitch ring
    ring = wx.Colour(232, 150, 60) if dark else COPPER
    pen = wx.GraphicsPenInfo(ring).Width(13).Style(wx.PENSTYLE_SHORT_DASH).Cap(wx.CAP_ROUND)
    gc.SetPen(gc.CreatePen(pen))
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    gc.DrawEllipse(cx - 72, cy - 72, 144, 144)

    # the via: copper annular ring with a radial highlight, dark drill
    r, hole = 48, 19
    gc.SetBrush(gc.CreateRadialGradientBrush(cx - 16, cy - 18, cx, cy, r, COPPER_HI, COPPER))
    gc.SetPen(wx.Pen(wx.Colour(255, 214, 150) if dark else COPPER_DK, 4))
    gc.DrawEllipse(cx - r, cy - r, 2 * r, 2 * r)
    gc.SetPen(wx.TRANSPARENT_PEN)
    gc.SetBrush(wx.Brush(HOLE))
    gc.DrawEllipse(cx - hole, cy - hole, 2 * hole, 2 * hole)

    # + badge, bottom right, with a cut-out ring so it separates from the via
    bx = by = 148
    br = 38
    gc.SetPen(wx.Pen(wx.Colour(38, 38, 42) if dark else wx.Colour(255, 255, 255), 9))
    gc.SetBrush(gc.CreateLinearGradientBrush(bx - br, by - br, bx + br, by + br, GREEN_HI, GREEN_LO))
    gc.DrawEllipse(bx - br, by - br, 2 * br, 2 * br)
    gc.SetPen(wx.Pen(wx.Colour(255, 255, 255), 13))
    gc.StrokeLine(bx, by - 20, bx, by + 20)
    gc.StrokeLine(bx - 20, by, bx + 20, by)

    del gc
    dc.SelectObject(wx.NullBitmap)
    img = bmp.ConvertToImage()
    img.Rescale(size, size, wx.IMAGE_QUALITY_HIGH).SaveFile(path, wx.BITMAP_TYPE_PNG)


if __name__ == "__main__":
    app = wx.App(False)
    draw(os.path.join(ROOT, "plugins", "icon.png"), dark=False)
    draw(os.path.join(ROOT, "plugins", "icon_dark.png"), dark=True)
    draw(os.path.join(ROOT, "resources", "icon.png"), dark=False, size=64)
    print("icons written")
