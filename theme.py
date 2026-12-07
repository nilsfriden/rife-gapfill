"""The family look for tkinter apps: colors, fonts, icon, header, check boxes,
progress bar and dialog. Shared with Drive Index.

The values are the design system's tokens. To use the look in another tkinter
app, copy this file, the fonts folder and that app's icon.ico, then call
apply(root, px) before building any widget.
"""
import ctypes
import os
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG = "#16181D"           # bg: window and bars
PANEL = "#0B0C0E"        # bg-well: fields, lists, logs
SEP = "#2A2D33"          # line
FIELD_LINE = "#6B6F78"   # line-strong: border of fields and checkboxes
BTN = "#1F2228"          # control
HOVER = "#2C3037"        # control-hover
TRACK = "#3A3D44"        # track
TEXT = "#ECEAE5"
DIM = "#9A9BA0"          # text-muted
DIMMER = "#62656D"       # text-disabled
ACCENT = "#F2A541"       # the one lit thing: dot, primary button, focus
ACCENT_HI = "#F7BC6B"    # accent-hover
ACCENT_LOW = "#D98C2B"   # accent-pressed
ON_ACCENT = "#16181D"
SELECTED = "#3A2C1A"     # accent-soft: the selected row
INFO = "#4FB3FF"         # the second kind of data (image sequences, repeated frames)
OK = "#8FD6A5"
WARN = "#F0C46A"
ERROR = "#F19A96"

# Named fonts, created by apply(). Sizes are pixels at 96 dpi.
FONT = "NilsControl"         # 13 mono: labels, buttons, values, lists
FONT_SMALL = "NilsSmall"     # 12 mono: status bar, version, units
FONT_LABEL = "NilsLabel"     # 11 mono: section labels, table headers, status tokens, in capitals
FONT_SEARCH = "NilsSearch"   # 17 mono: the one large input
FONT_BODY = "NilsBody"       # 14 Jost: sentences in dialogs and hints
FONT_HELP = "NilsHelp"       # 12 Jost: hover help
FONT_TITLE = "NilsTitle"     # 14 Jost SemiBold: the name in the header
SIZES = {FONT: ("mono", 13), FONT_SMALL: ("mono", 12), FONT_LABEL: ("mono", 11),
         FONT_SEARCH: ("mono", 17), FONT_BODY: ("sans", 14), FONT_HELP: ("sans", 12),
         FONT_TITLE: ("title", 14)}
FONT_FILES = ("JetBrainsMono-Regular.ttf", "Jost-400.ttf", "Jost-500.ttf", "Jost-600.ttf")

# Icons as (color, x0, y0, x1, y1) rectangles on a 20 x 16 grid.
ICONS = {
    "drive": [(DIM, 1, 4, 15, 12), (PANEL, 2, 5, 14, 11), (DIM, 10, 8, 13, 10)],
    "folder": [(DIM, 1, 3, 7, 5), (DIM, 1, 5, 15, 13)],
    "file": [(DIMMER, 3, 2, 13, 14), (PANEL, 4, 3, 12, 13), (DIMMER, 6, 6, 10, 7),
             (DIMMER, 6, 9, 10, 10)],
    "frames": [(INFO, 1, 3, 11, 10), (PANEL, 2, 4, 10, 9), (INFO, 5, 6, 15, 13),
               (PANEL, 6, 7, 14, 12)],
}


def resource(*parts):
    """Path of a file shipped with the app, run from source or from the built exe."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def mix(color, background, amount):
    """`color` at `amount` (0 to 1) over `background`, as one solid color."""
    fore = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    back = [int(background[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(b + (f - b) * amount) for f, b in zip(fore, back))


def icons(root, px):
    made = {}
    for name, shapes in ICONS.items():
        image = made[name] = tk.PhotoImage(master=root, width=px(20), height=px(16))
        for color, x0, y0, x1, y1 in shapes:
            image.put(color, to=(px(x0), px(y0), px(x1), px(y1)))
    return made


def paint(root, size, background, *layers):
    """A smooth size x size image. Each layer is (color, covers), painted in order.

    covers(x, y) says whether a point, in pixels, lies inside the layer's shape.
    """
    offsets = [(i + 0.5) / 4 for i in range(4)]
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            color = background
            for ink, covers in layers:
                part = sum(covers(x + dx, y + dy) for dx in offsets for dy in offsets) / 16
                if part:
                    color = mix(ink, color, part)
            row.append(color)
        rows.append("{" + " ".join(row) + "}")
    image = tk.PhotoImage(master=root, width=size, height=size)
    image.put(" ".join(rows))
    return image


def disc(size, radius):
    """The points within radius of the middle of a size x size image."""
    middle = size / 2
    return lambda x, y: (x - middle) ** 2 + (y - middle) ** 2 <= radius * radius


def inset(size, by):
    """The points at least `by` pixels inside the edge of a size x size image."""
    return lambda x, y: by <= x <= size - by and by <= y <= size - by


def stroke(points, width):
    """The points within width / 2 of the line through `points`."""
    def covers(x, y):
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            along = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
            along = min(max(along, 0), 1)
            if (x - ax - along * (bx - ax)) ** 2 + (y - ay - along * (by - ay)) ** 2 <= width * width / 4:
                return True
        return False
    return covers


def dot(root, size, color, background=BG):
    """A filled circle, size pixels across: the lit dot, or a status dot."""
    return paint(root, size, background, (color, disc(size, size / 2)))


def indicators(root, px):
    """Check box and radio button images, one per state.

    A box is a well with a field border. Ticked, it is lit, with a dark mark.
    """
    size = px(14)
    mark = [(size * x, size * y) for x, y in ((0.24, 0.52), (0.43, 0.71), (0.77, 0.30))]

    def check(border, fill, marked=None):
        layers = [(fill, inset(size, 1))]
        if marked:
            layers.append((marked, stroke(mark, size * 0.14)))
        return paint(root, size, border, *layers)

    def radio(border, fill, marked=None):
        layers = [(border, disc(size, size / 2)), (fill, disc(size, size / 2 - 1))]
        if marked:
            layers.append((marked, disc(size, size * 3 / 14)))
        return paint(root, size, BG, *layers)

    return {name: {"off": draw(FIELD_LINE, PANEL), "off-hover": draw(TEXT, PANEL),
                   "off-disabled": draw(SEP, BG),
                   "on": draw(ACCENT, ACCENT, ON_ACCENT),
                   "on-hover": draw(ACCENT_HI, ACCENT_HI, ON_ACCENT),
                   "on-focus": draw(TEXT, ACCENT, ON_ACCENT),
                   "on-disabled": draw(TRACK, TRACK, BG)}
            for name, draw in (("check", check), ("radio", radio))}


def tick(root, on):
    """The check box image for a table row, ticked or empty. Needs apply() first."""
    return root.nils_indicators["check"]["on" if on else "off"]


def well(parent):
    """A sunken panel with a hairline border: the frame around a list, log or preview."""
    return tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=SEP)


def wordmark(parent, px, name):
    """The lit dot and the app's name in spaced capitals: the left end of the header."""
    face = tkfont.Font(root=parent, name=FONT_TITLE, exists=True)
    size, gap, spacing = px(8), px(12), px(2)
    letters = name.upper()
    height = max(face.metrics("linespace"), size)
    width = size + gap + sum(face.measure(letter) + spacing for letter in letters)
    canvas = tk.Canvas(parent, width=width, height=height, bg=BG, highlightthickness=0)
    canvas.dot = dot(parent, size, ACCENT)  # kept here so it is not garbage-collected
    canvas.create_image(0, height // 2, image=canvas.dot, anchor="w")
    x = size + gap
    for letter in letters:
        canvas.create_text(x, height // 2, text=letter, anchor="w", font=FONT_TITLE, fill=TEXT)
        x += face.measure(letter) + spacing
    return canvas


class Progress(tk.Frame):
    """A thin bar: track with an accent fill. set(done, total) moves it."""

    def __init__(self, parent, px):
        super().__init__(parent, bg=TRACK, height=px(4))
        self.fill = tk.Frame(self, bg=ACCENT)

    def set(self, done, total):
        part = min(max(done / total, 0), 1) if total else 0
        if part:
            self.fill.place(x=0, y=0, relheight=1, relwidth=part)
        else:
            self.fill.place_forget()


def dark_titlebar(window):
    """Dark title bar, in the window's own color where Windows 11 allows it."""
    if os.name != "nt":
        return
    window.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    on = ctypes.c_int(1)
    for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, new and old builds
        if set_attribute(hwnd, attribute, ctypes.byref(on), ctypes.sizeof(on)) == 0:
            break
    for attribute, color in ((35, BG), (34, SEP)):  # caption and border color, as 0xBBGGRR
        value = ctypes.c_int(int(color[5:7] + color[3:5] + color[1:3], 16))
        set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))


def make_fonts(root, px):
    """Load the bundled fonts for this process only, then create the named fonts."""
    if os.name == "nt":
        for name in FONT_FILES:
            ctypes.windll.gdi32.AddFontResourceExW(resource("fonts", name), 0x10, 0)  # FR_PRIVATE
    have = set(tkfont.families(root))

    def first(*names):
        return next((name for name in names if name in have), names[-1])
    sans = first("Jost", "Segoe UI", "Helvetica Neue", "DejaVu Sans", "Arial")
    faces = {
        "mono": (first("JetBrains Mono", "Consolas", "Menlo", "DejaVu Sans Mono", "Courier New"),
                 "normal"),
        "sans": (sans, "normal"),
        "title": ("Jost SemiBold", "normal") if "Jost SemiBold" in have else (sans, "bold"),
    }
    existing = tkfont.names(root)
    for name, (face, size) in SIZES.items():
        family, weight = faces[face]
        root.tk.call("font", "configure" if name in existing else "create", name,
                     "-family", family, "-size", -px(size), "-weight", weight)


def apply(root, px):
    """px scales a 96-dpi pixel count to the current display."""
    make_fonts(root, px)
    try:
        root.iconbitmap(default=resource("icon.ico"))
    except tk.TclError:
        pass  # no icon beside the app, or not on Windows: keep the default
    root.configure(bg=BG)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL, bordercolor=SEP,
                 lightcolor=BG, darkcolor=BG, troughcolor=TRACK, focuscolor=BG,
                 selectbackground=ACCENT, selectforeground=ON_ACCENT, insertcolor=TEXT,
                 font=FONT, relief="flat")
    st.configure("Dim.TLabel", foreground=DIM)
    st.configure("Status.TLabel", foreground=DIM, font=FONT_SMALL)
    st.configure("Version.TLabel", foreground=DIM, font=FONT_SMALL)
    st.configure("Section.TLabel", foreground=DIM, font=FONT_LABEL)
    st.configure("Token.TLabel", foreground=DIM, font=FONT_LABEL)
    st.configure("Busy.Token.TLabel", foreground=ACCENT)
    st.configure("Body.TLabel", font=FONT_BODY)
    st.configure("Hint.TLabel", background=PANEL, foreground=DIM, font=FONT_BODY)
    st.configure("Sep.TFrame", background=SEP)

    st.configure("TButton", background=BTN, bordercolor=SEP, lightcolor=BTN, darkcolor=BTN,
                 padding=(px(12), px(1)))
    st.map("TButton",
           background=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)],
           foreground=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", DIM), ("active", FIELD_LINE)],
           lightcolor=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)],
           darkcolor=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)])
    st.configure("Accent.TButton", background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                 lightcolor=ACCENT, darkcolor=ACCENT)
    st.map("Accent.TButton",
           background=[("disabled", BTN), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)],
           foreground=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", TEXT), ("active", ACCENT_HI)],
           lightcolor=[("disabled", BTN), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)],
           darkcolor=[("disabled", BTN), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)])

    st.configure("TEntry", bordercolor=FIELD_LINE, lightcolor=PANEL, darkcolor=PANEL,
                 padding=(px(8), px(2)), placeholderforeground=DIM)
    st.map("TEntry", bordercolor=[("disabled", SEP), ("focus", ACCENT), ("hover", DIM)],
           lightcolor=[("disabled", BG), ("focus", PANEL)], darkcolor=[("disabled", BG)],
           fieldbackground=[("disabled", BG)], foreground=[("disabled", DIMMER)])
    st.configure("TCombobox", background=BTN, bordercolor=FIELD_LINE, arrowcolor=TEXT,
                 lightcolor=PANEL, darkcolor=PANEL, padding=(px(8), px(2)), arrowsize=px(12))
    st.map("TCombobox",
           fieldbackground=[("disabled", BG), ("readonly", PANEL)],
           foreground=[("disabled", DIMMER), ("readonly", TEXT)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)],
           background=[("active", HOVER), ("pressed", TRACK)],
           lightcolor=[("focus", PANEL)], arrowcolor=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", ACCENT), ("hover", DIM)])
    for option, value in (("background", PANEL), ("foreground", TEXT),
                          ("selectBackground", SELECTED), ("selectForeground", TEXT),
                          ("font", FONT), ("borderWidth", 0)):
        root.option_add(f"*TCombobox*Listbox.{option}", value)
    for option, value in (("background", BTN), ("foreground", TEXT),
                          ("activeBackground", HOVER), ("activeForeground", TEXT),
                          ("disabledForeground", DIMMER), ("font", FONT), ("borderWidth", 0),
                          ("activeBorderWidth", 0), ("relief", "flat")):
        root.option_add(f"*Menu.{option}", value)

    # Check boxes and radio buttons are drawn, so they match the ticks in tables.
    root.nils_indicators = indicators(root, px)
    for kind, widget in (("check", "Checkbutton"), ("radio", "Radiobutton")):
        made, element = root.nils_indicators[kind], f"Nils.{kind}"
        if element not in st.element_names():
            st.element_create(
                element, "image", made["off"],
                ("disabled", "selected", made["on-disabled"]), ("disabled", made["off-disabled"]),
                ("selected", "focus", made["on-focus"]), ("selected", "active", made["on-hover"]),
                ("selected", made["on"]), ("focus", made["off-hover"]),
                ("active", made["off-hover"]), sticky="w", width=px(14) + px(8))
        st.layout("T" + widget, [(widget + ".padding", {"sticky": "nswe", "children": [
            (element, {"side": "left", "sticky": ""}),
            (widget + ".focus", {"side": "left", "sticky": "w", "children": [
                (widget + ".label", {"sticky": "nswe"})]})]})])
        st.map("T" + widget, background=[("active", BG)], foreground=[("disabled", DIMMER)])

    st.configure("Vertical.TScrollbar", background=BTN, troughcolor=PANEL, bordercolor=PANEL,
                 lightcolor=BTN, darkcolor=BTN, arrowcolor=DIM, gripsize=0, arrowsize=px(11))
    st.map("Vertical.TScrollbar", background=[("disabled", PANEL), ("active", HOVER)],
           lightcolor=[("disabled", PANEL)], darkcolor=[("disabled", PANEL)],
           arrowcolor=[("disabled", TRACK), ("active", TEXT)])
    st.configure("Sash", background=BG, bordercolor=BG, lightcolor=BG, gripsize=0,
                 sashthickness=px(10))

    st.configure("Treeview", background=PANEL, lightcolor=PANEL, darkcolor=PANEL,
                 rowheight=px(26), indicatorsize=px(9))
    # Flat lists have nothing to expand, so drop the space for the arrow.
    st.layout("Flat.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"sticky": "nswe"})]})])
    st.configure("Flat.Treeview.Item", padding=(px(3), 0, 0, 0))
    st.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)],
           bordercolor=[("focus", FIELD_LINE)])
    st.configure("Treeview.Heading", foreground=DIM, font=FONT_LABEL, bordercolor=BG,
                 padding=(px(3), px(4)))
    st.map("Treeview.Heading", background=[("active", HOVER)], foreground=[("active", TEXT)])


def dialog(root, px, title, text, buttons=("OK",), details=""):
    """Modal message in the app's style. Returns the clicked button's text.

    The first button is the default (Enter). Escape or closing returns None.
    """
    answer = []
    window = tk.Toplevel(root, bg=BG)
    window.withdraw()
    window.title(title)
    window.transient(root)
    window.resizable(False, False)
    body = ttk.Frame(window, padding=px(24))
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=text, style="Body.TLabel", wraplength=px(560),
              justify="left").pack(anchor="w")

    if details:
        box = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=SEP)
        box.pack(fill="both", pady=(px(12), 0))
        lines = details.count("\n") + 1
        listing = tk.Text(box, width=84, height=min(max(lines * 2, 3), 14), wrap="char",
                          bg=PANEL, fg=DIM, font=FONT_SMALL, relief="flat", borderwidth=0,
                          highlightthickness=0, padx=px(10), pady=px(8), spacing3=px(4),
                          selectbackground=ACCENT, selectforeground=ON_ACCENT)
        bar = ttk.Scrollbar(box, command=listing.yview)
        listing.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        listing.pack(side="left", fill="both", expand=True)
        listing.insert("1.0", details)
        listing.configure(state="disabled")

    def choose(name):
        answer.append(name)
        window.destroy()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=(px(16), 0))
    made = [ttk.Button(row, text=name, command=lambda n=name: choose(n),
                       style="TButton" if i else "Accent.TButton")
            for i, name in enumerate(buttons)]
    for button in reversed(made):
        button.pack(side="right", padx=(px(8), 0))
        button.bind("<Return>", lambda e: e.widget.invoke())
    window.bind("<Escape>", lambda e: window.destroy())

    window.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - window.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - window.winfo_reqheight()) // 3
    window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    dark_titlebar(window)
    window.deiconify()
    window.wait_visibility()
    window.grab_set()
    made[0].focus_set()
    root.wait_window(window)
    return answer[0] if answer else None
