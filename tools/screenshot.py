"""Render the plugin dialog to docs/dialog.png for the README.

  "C:/Program Files/KiCad/10.0/bin/python.exe" tools/screenshot.py BOARD.kicad_pcb

The dialog opens on screen for about a second while it is captured. The settings path it
shows is replaced by a neutral example path so no local folder names end up in the image.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

if sys.platform == "win32":
    # without this, Windows display scaling gives wx scaled window coordinates while the
    # screen copy reads real pixels, and the capture lands in the wrong place
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

import wx       # noqa: E402
import pcbnew   # noqa: E402


def visible_rect(win):
    """The window's visible frame. On Windows the plain window rect also includes invisible
    resize borders, which would capture whatever is behind the dialog."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        DWMWA_EXTENDED_FRAME_BOUNDS = 9
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(win.GetHandle()), DWMWA_EXTENDED_FRAME_BOUNDS,
                ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
            return wx.Rect(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    return win.GetScreenRect()


def main():
    app = wx.App(False)     # before importing the plugin: its register() asserts outside KiCad,
    from plugins import dialog  # and wx turns that into a catchable error only once an App exists
    board = pcbnew.LoadBoard(sys.argv[1])
    board.SetFileName(os.path.join("C:\\", "projects", "my_board", "my_board.kicad_pcb"))
    # plain backdrop, so the dialog's rounded corners show a neutral colour, not other windows
    PAD = 24
    back = wx.Frame(None, style=wx.FRAME_NO_TASKBAR | wx.BORDER_NONE | wx.STAY_ON_TOP)
    back.SetBackgroundColour(wx.Colour(222, 226, 230))
    dlg = dialog.StitchDialog(back, board)
    dlg.SetSize(dlg.FromDIP(wx.Size(1180, 990)))   # tall enough to show every section
    dlg.fence.SetValue(True)                        # show the fence in the preview
    dlg.on_change(None)
    dlg.SetPosition(wx.Point(20 + PAD, 20 + PAD))
    sz = dlg.GetSize()
    back.SetRect(wx.Rect(20, 20, sz.width + 2 * PAD, sz.height + 2 * PAD))
    back.Show()
    dlg.SetWindowStyle(dlg.GetWindowStyle() | wx.STAY_ON_TOP)
    dlg.Show()

    def grab():
        dlg.Raise()
        wx.SafeYield()
        # child controls paint themselves, so copy the finished pixels from the screen
        r = visible_rect(dlg).Inflate(12, 12)
        sd = wx.ScreenDC()
        bmp = wx.Bitmap(r.width, r.height)
        mem = wx.MemoryDC(bmp)
        mem.Blit(0, 0, r.width, r.height, sd, r.x, r.y)
        mem.SelectObject(wx.NullBitmap)
        out = os.path.join(ROOT, "docs", "dialog.png")
        bmp.SaveFile(out, wx.BITMAP_TYPE_PNG)
        print("wrote", out, r.width, "x", r.height)
        dlg.Destroy()
        back.Destroy()
        app.ExitMainLoop()

    wx.CallLater(1200, grab)
    app.MainLoop()


if __name__ == "__main__":
    main()
