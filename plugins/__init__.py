"""KiCad action plugin: place stitching vias under explicit, saved rules.

Install from KiCad's Plugin and Content Manager, or copy this folder to
  <KiCad documents>/10.0/scripting/plugins/via_stitching
then in the PCB editor: Tools > External Plugins > Refresh Plugins.
"""
try:
    import pcbnew
    import wx
except ImportError:          # imported outside KiCad (cli.py imports engine directly)
    pcbnew = None

if pcbnew is not None:
    import os

    class ViaStitchingPlugin(pcbnew.ActionPlugin):
        def defaults(self):
            self.name = "Via stitching"
            self.category = "Modify PCB"
            self.description = "Place stitching vias for a net under saved clearance, pattern and layer rules"
            self.show_toolbar_button = True
            here = os.path.dirname(__file__)
            self.icon_file_name = os.path.join(here, "icon.png")
            self.dark_icon_file_name = os.path.join(here, "icon_dark.png")

        def Run(self):
            from . import engine
            from .dialog import StitchDialog

            board = pcbnew.GetBoard()
            parent = wx.FindWindowByName("PcbFrame")
            dlg = StitchDialog(parent, board)
            try:
                if dlg.ShowModal() != wx.ID_OK or not dlg.action:
                    return
                s = dlg.settings
            finally:
                dlg.Destroy()

            engine.save_settings(board, s)
            if dlg.action == "remove":
                n = engine.remove_group(board, s.group_name)
                pcbnew.Refresh()
                wx.MessageBox(f"Removed {n} vias from group \"{s.group_name}\".", "Via stitching", wx.OK, parent)
                return

            busy = wx.BusyInfo("Placing stitching vias… (zone fills can take a minute)", parent)
            try:
                report = engine.run(board, s, progress=lambda m: wx.Yield())
            except Exception as e:  # show the reason instead of a silent failure
                del busy
                wx.MessageBox(f"Nothing was placed.\n\n{e}", "Via stitching", wx.OK | wx.ICON_ERROR, parent)
                return
            del busy
            pcbnew.Refresh()
            wx.MessageBox(engine.format_report(report, s), "Via stitching", wx.OK, parent)

    try:
        ViaStitchingPlugin().register()
    except Exception:        # not inside the PCB editor (e.g. imported by a test or script)
        pass
