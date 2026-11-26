"""wx dialog for the via stitching plugin."""
import wx

from . import engine
from .preview import PreviewPanel

PATTERNS = [("fill", "Fill: as many as fit, at least the pitch apart"),
            ("staggered", "Staggered grid (triangular)"),
            ("grid", "Square grid")]

# (field, label, unit / hint)
NUMBERS = [
    ("via_diameter", "Via diameter", "mm"),
    ("via_drill", "Via drill", "mm"),
    ("pitch", "Spacing between new vias", "mm, centre to centre"),
    ("scan_step", "Search step (fill only)", "mm, smaller = tighter fit, slower"),
]
CLEARANCES = [
    ("clear_track", "To tracks", "mm, copper to copper"),
    ("clear_pad", "To pads and holes", "mm, copper to copper"),
    ("clear_via", "To existing vias", "mm, copper to copper"),
    ("edge_clearance", "To board edge", "mm"),
    ("courtyard_margin", "Outside courtyards by", "mm"),
]
KEEPOUT = [
    ("keepout_nets", "Keep away from nets", "comma separated, * and ? wildcards"),
    ("keepout_net_distance", "  by", "mm"),
    ("keepout_footprints", "Keep away from parts", "references, comma separated"),
    ("keepout_fp_distance", "  by", "mm"),
]
LAYERS = [
    ("required_layers", "Must sit in the net's pour on", "layer names, e.g. In2.Cu"),
    ("min_net_layers", "…and on at least", "layers in total"),
    ("plane_layers", "Plane layers (optional)", "layer names"),
    ("plane_nets", "Plane nets (optional)", "stay inside these nets' pour there"),
]
FENCE = [
    ("fence_inset", "Fence distance from edge", "mm, to via centre"),
    ("fence_pitch", "Fence spacing", "mm"),
]


class StitchDialog(wx.Dialog):
    def __init__(self, parent, board):
        super().__init__(parent, title="Via stitching", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.board = board
        self.s = engine.load_settings(board)
        self.ctrls = {}
        nets = sorted(str(n) for n in board.GetNetsByName().keys() if str(n))

        outer = wx.BoxSizer(wx.VERTICAL)
        scroll = wx.ScrolledWindow(self, style=wx.VSCROLL)
        scroll.SetScrollRate(0, 12)
        body = wx.BoxSizer(wx.VERTICAL)

        def section(title):
            box = wx.StaticBoxSizer(wx.VERTICAL, scroll, title)
            grid = wx.FlexGridSizer(0, 3, 6, 8)
            grid.AddGrowableCol(2, 1)        # the hint column takes the spare width
            box.Add(grid, 0, wx.EXPAND | wx.ALL, 6)
            body.Add(box, 0, wx.EXPAND | wx.ALL, 6)
            return box.GetStaticBox(), grid

        num_w = self.FromDIP(80)             # numbers: compact
        text_w = self.FromDIP(280)           # nets, parts, layer lists: wide

        def row(parent, grid, key, label, hint):
            grid.Add(wx.StaticText(parent, label=label), 0, wx.ALIGN_CENTER_VERTICAL)
            val = getattr(self.s, key)
            wide = isinstance(val, str)
            c = wx.TextCtrl(parent, value=str(val), size=wx.Size(text_w if wide else num_w, -1))
            grid.Add(c, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(wx.StaticText(parent, label=hint), 0, wx.ALIGN_CENTER_VERTICAL)
            self.ctrls[key] = c

        p, g = section("Net and via")
        g.Add(wx.StaticText(p, label="Net"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.net = wx.ComboBox(p, value=self.s.net, choices=nets, size=wx.Size(text_w, -1))
        g.Add(self.net, 0)
        g.Add(wx.StaticText(p, label=""))
        g.Add(wx.StaticText(p, label="Pattern"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.pattern = wx.Choice(p, choices=[t for _, t in PATTERNS], size=wx.Size(text_w, -1))
        self.pattern.SetSelection([k for k, _ in PATTERNS].index(self.s.pattern) if self.s.pattern in dict(PATTERNS) else 0)
        g.Add(self.pattern, 0)
        g.Add(wx.StaticText(p, label=""))
        for k, l, h in NUMBERS:
            row(p, g, k, l, h)

        p, g = section("Clearances (from the via's copper)")
        for k, l, h in CLEARANCES:
            row(p, g, k, l, h)
        self.avoid_crt = wx.CheckBox(p, label="Stay out of part courtyards (both sides)")
        self.avoid_crt.SetValue(self.s.avoid_courtyards)
        g.Add(self.avoid_crt); g.Add((0, 0)); g.Add((0, 0))

        p, g = section("Keep-out")
        for k, l, h in KEEPOUT:
            row(p, g, k, l, h)

        p, g = section("Layers and pours")
        for k, l, h in LAYERS:
            row(p, g, k, l, h)
        self.protect = wx.CheckBox(p, label="Never sit in another net's pour on the outer layers")
        self.protect.SetValue(self.s.protect_other_pours)
        g.Add(self.protect); g.Add((0, 0)); g.Add((0, 0))

        p, g = section("Edge fence")
        self.fence = wx.CheckBox(p, label="Add a row of vias along the board edge")
        self.fence.SetValue(self.s.fence)
        g.Add(self.fence); g.Add((0, 0)); g.Add((0, 0))
        for k, l, h in FENCE:
            row(p, g, k, l, h)

        p, g = section("Run")
        row(p, g, "group_name", "Group name", "new vias go into this group")
        self.replace = wx.CheckBox(p, label="Replace the vias from the last run")
        self.replace.SetValue(self.s.replace_existing)
        self.refill = wx.CheckBox(p, label="Refill zones before and after")
        self.refill.SetValue(self.s.refill_zones)
        g.Add(self.replace); g.Add((0, 0)); g.Add((0, 0))
        g.Add(self.refill); g.Add((0, 0)); g.Add((0, 0))

        scroll.SetSizer(body)
        scroll.FitInside()
        self.preview = PreviewPanel(self)
        split = wx.BoxSizer(wx.HORIZONTAL)
        split.Add(scroll, 3, wx.EXPAND)
        split.Add(self.preview, 2, wx.EXPAND | wx.LEFT, 4)
        outer.Add(split, 1, wx.EXPAND)

        path = engine.config_path(board) or "(save the board first)"
        outer.Add(wx.StaticText(self, label="Settings are saved to " + path), 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_remove = wx.Button(self, label="Remove stitching")
        self.btn_save = wx.Button(self, label="Save settings")
        self.btn_run = wx.Button(self, wx.ID_OK, label="Place vias")
        cancel = wx.Button(self, wx.ID_CANCEL, label="Close")
        btns.Add(self.btn_remove, 0, wx.RIGHT, 6)
        btns.Add(self.btn_save, 0, wx.RIGHT, 6)
        btns.AddStretchSpacer()
        btns.Add(cancel, 0, wx.RIGHT, 6)
        btns.Add(self.btn_run, 0)
        outer.Add(btns, 0, wx.EXPAND | wx.ALL, 10)
        self.btn_run.SetDefault()

        self.SetSizer(outer)
        self.SetSize(self.FromDIP(wx.Size(1180, 780)))
        self.btn_save.Bind(wx.EVT_BUTTON, self.on_save)
        self.btn_remove.Bind(wx.EVT_BUTTON, self.on_remove)
        self.btn_run.Bind(wx.EVT_BUTTON, self.on_run)
        self.action = None

        # redraw the preview whenever anything on the form changes
        for c in self.ctrls.values():
            c.Bind(wx.EVT_TEXT, self.on_change)
        self.net.Bind(wx.EVT_TEXT, self.on_change)
        self.pattern.Bind(wx.EVT_CHOICE, self.on_change)
        for cb in (self.avoid_crt, self.protect, self.fence, self.replace, self.refill):
            cb.Bind(wx.EVT_CHECKBOX, self.on_change)
        self.on_change(None)

    def on_change(self, _):
        try:
            self.preview.update(self.read())
        except ValueError as e:
            self.preview.update(None, str(e))

    def read(self):
        """Read the form into a Settings. Raises ValueError with a readable message."""
        s = engine.Settings.from_dict(self.s.to_dict())
        s.net = self.net.GetValue().strip()
        s.pattern = PATTERNS[max(0, self.pattern.GetSelection())][0]
        for key, c in self.ctrls.items():
            cur = getattr(s, key)
            txt = c.GetValue().strip()
            if isinstance(cur, (int, float)) and not isinstance(cur, bool):
                try:
                    val = type(cur)(float(txt)) if isinstance(cur, int) else float(txt)
                except ValueError:
                    raise ValueError(f"“{txt}” is not a number ({key.replace('_', ' ')}).")
                if val < 0:
                    raise ValueError(f"{key.replace('_', ' ')} can't be negative.")
                setattr(s, key, val)
            else:
                setattr(s, key, txt)
        s.avoid_courtyards = self.avoid_crt.GetValue()
        s.protect_other_pours = self.protect.GetValue()
        s.fence = self.fence.GetValue()
        s.replace_existing = self.replace.GetValue()
        s.refill_zones = self.refill.GetValue()
        if s.via_drill >= s.via_diameter:
            raise ValueError("The via drill must be smaller than the via diameter.")
        if s.pitch <= 0 or s.scan_step <= 0 or s.fence_pitch <= 0:
            raise ValueError("Spacing, search step and fence spacing must be above 0.")
        return s

    def _read_or_warn(self):
        try:
            return self.read()
        except ValueError as e:
            wx.MessageBox(str(e), "Via stitching", wx.OK | wx.ICON_WARNING, self)
            return None

    def on_save(self, _):
        s = self._read_or_warn()
        if s:
            p = engine.save_settings(self.board, s)
            wx.MessageBox(f"Saved to {p}" if p else "Save the board first.", "Via stitching", wx.OK, self)

    def on_remove(self, _):
        s = self._read_or_warn()
        if s:
            self.settings, self.action = s, "remove"
            self.EndModal(wx.ID_OK)

    def on_run(self, _):
        s = self._read_or_warn()
        if s:
            self.settings, self.action = s, "run"
            self.EndModal(wx.ID_OK)
