"""The family look for tkinter apps: colors, fonts, icon, header, buttons, fields,
check boxes, sliders, progress bar and dialog. Shared by Equirect to UV, RIFE Gapfill
and Drive Index. Runs on Windows and macOS.

The values are the design system's tokens. To use the look in another tkinter
app, copy this file, the fonts folder and that app's icon.ico, then call
apply(root, px) before building any widget, with px from scaler(root).

One typeface: Inter is everything a window says. JetBrains Mono (FONT_DATA) is
only for the lines of a log and for checksums; an app without those leaves the
mono file out of its fonts folder.

Windows: buttons, fields and wells get their round corners from images that ttk
stretches. macOS: Tk counts in points there, so px does not scale. Tk's own
buttons ignore their colors there, so use ttk widgets only. Corners stay square,
and menus and their colors are left to the system.
"""
import base64
import ctypes
import math
import os
import struct
import sys
import tempfile
import tkinter as tk
import zlib
from tkinter import font as tkfont
from tkinter import ttk

MAC = sys.platform == "darwin"

BG = "#1A1A1C"           # bg: window, title bar and bars
PANEL = "#111113"        # bg-well: fields, lists, logs
SEP = "#2C2C30"          # line
FIELD_LINE = "#6A6A70"   # line-strong: border of fields and checkboxes
BTN = "#2C2C30"          # control; its outline (control-line) is the same color
HOVER = "#38383D"        # control-hover
TRACK = "#3E3E43"        # track
TEXT = "#EDEDEA"
DIM = "#A3A3A8"          # text-muted
DIMMER = "#66666B"       # text-disabled
ACCENT = "#F2A541"       # the one lit thing: dot, primary button, focus
ACCENT_HI = "#F7BC6B"    # accent-hover
ACCENT_LOW = "#D98C2B"   # accent-pressed
ON_ACCENT = "#1A1A1C"
SELECTED = "#3A2E1C"     # accent-soft: the selected row
INFO = "#4FB3FF"         # the second kind of data (image sequences, repeated frames)
OK = "#8FD6A5"
WARN = "#F0C46A"
ERROR = "#F19A96"

# Fixed measures, in pixels at 96 dpi.
CONTROL_H = 30           # buttons, fields and dropdowns
ROW_H = 28               # a row in a list or table
BAR_H = 40               # the header
RADIUS = 6               # buttons, fields, lists and wells

# Named fonts, created by apply(). Sizes are pixels at 96 dpi.
FONT = "NilsControl"         # Inter 13: labels, values, lists, sentences in dialogs
FONT_BUTTON = "NilsButton"   # Inter Medium 13: buttons and tabs
FONT_SMALL = "NilsSmall"     # Inter 12: status bar, version, the line under a progress bar, hover help
FONT_LABEL = "NilsLabel"     # Inter Medium 12: section labels, table headers, status tokens
FONT_TITLE = "NilsTitle"     # Inter SemiBold 13: the name in the header
FONT_HEAD = "NilsHead"       # Inter SemiBold 15: the headline of a dialog or a status card
FONT_DATA = "NilsData"       # JetBrains Mono 12: the log and checksums, nothing else
SIZES = {FONT: ("sans", 13), FONT_BUTTON: ("medium", 13), FONT_SMALL: ("sans", 12),
         FONT_LABEL: ("medium", 12), FONT_TITLE: ("semibold", 13), FONT_HEAD: ("semibold", 15),
         FONT_DATA: ("mono", 12)}
# The mono file is only in the fonts folder of an app that shows a log.
FONT_FILES = ("Inter-400.ttf", "Inter-500.ttf", "Inter-600.ttf", "JetBrainsMono-Regular.ttf")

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


def scaler(root):
    """px(n): n pixels at 96 dpi, as pixels on this display."""
    scale = 1 if MAC else root.winfo_fpixels("1i") / 96
    return lambda n: int(n * scale + 0.5)


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(color, background, amount):
    """`color` at `amount` (0 to 1) over `background`, as one solid color."""
    return "#%02x%02x%02x" % tuple(round(b + (f - b) * amount) for f, b in zip(rgb(color), rgb(background)))


def icons(root, px):
    made = {}
    for name, shapes in ICONS.items():
        image = made[name] = tk.PhotoImage(master=root, width=px(20), height=px(16))
        for color, x0, y0, x1, y1 in shapes:
            image.put(color, to=(px(x0), px(y0), px(x1), px(y1)))
    return made


# ---------------------------------------------------------------- drawn images

def paint(root, size, background, *layers):
    """A smooth image, size x size pixels, or (width, height).

    background is a color, or None to leave clear what the layers do not cover.
    Each layer is (color, distance), painted in order. distance(x, y) says how far
    a point, in pixels, is outside the layer's shape; inside it is negative.
    """
    width, height = size if isinstance(size, tuple) else (size, size)
    if MAC:
        return paint_retina(root, width, height, background, layers)
    return paint_pixels(root, width, height, 1, background, layers)


def paint_retina(root, width, height, background, layers):
    """Tk shows an ordinary image at half resolution on a Retina display.

    An nsimage (Tk 8.6.11 and later) keeps all its pixels, so draw at twice the
    size and show it at half.
    """
    double = paint_pixels(root, width, height, 2, background, layers)
    handle, path = tempfile.mkstemp(suffix=".png")
    os.close(handle)
    try:
        double.write(path, format="png")
        return NSImage(root, path, width, height)
    except tk.TclError:
        return paint_pixels(root, width, height, 1, background, layers)
    finally:
        os.remove(path)


class NSImage(tk.Image):
    """A macOS image, shown width x height points."""

    def __init__(self, root, path, width, height):
        super().__init__("nsimage", master=root,
                         cnf={"source": path, "as": "file", "width": width, "height": height})


def paint_pixels(root, width, height, zoom, background, layers):
    """The image for paint(), with zoom pixels to each of its own."""
    inks = [(rgb(color), distance) for color, distance in layers]
    ground = (*rgb(background), 1.0) if background else (0.0, 0.0, 0.0, 0.0)
    rows = []
    for y in range(height * zoom):
        row = bytearray()
        for x in range(width * zoom):
            red, green, blue, solid = ground
            for (r, g, b), distance in inks:
                part = 0.5 - distance((x + 0.5) / zoom, (y + 0.5) / zoom) * zoom
                if part <= 0:
                    continue
                part = min(part, 1.0)
                rest = solid * (1 - part)
                solid = part + rest
                red, green, blue = ((r * part + red * rest) / solid, (g * part + green * rest) / solid,
                                    (b * part + blue * rest) / solid)
            row += bytes((round(red), round(green), round(blue), round(solid * 255)))
        rows.append(bytes(row))
    data = png(width * zoom, height * zoom, rows)
    return tk.PhotoImage(master=root, data=base64.b64encode(data).decode("ascii"))


def png(width, height, rows):
    """A PNG file. rows: the red, green, blue and opacity bytes of each line of pixels."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    lines = b"".join(b"\0" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(lines)) + chunk(b"IEND", b""))


def disc(size, radius):
    """A circle around the middle of a size x size image."""
    middle = size / 2
    return lambda x, y: math.hypot(x - middle, y - middle) - radius


def rounded(width, height, radius, by=0, square=""):
    """A box with round corners, `by` pixels inside the edge of a width x height image.

    square: the corners to leave square, out of "nw ne se sw".
    """
    half_wide, half_high = width / 2 - by, height / 2 - by
    radius = max(radius - by, 0)

    def distance(x, y):
        x, y = x - width / 2, y - height / 2
        r = 0 if ("s" if y > 0 else "n") + ("e" if x > 0 else "w") in square else radius
        over_x, over_y = abs(x) - half_wide + r, abs(y) - half_high + r
        return math.hypot(max(over_x, 0), max(over_y, 0)) + min(max(over_x, over_y), 0) - r
    return distance


def stroke(points, width):
    """A line of the given width through `points`, with round ends."""
    def distance(x, y):
        nearest = float("inf")
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            along = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
            along = min(max(along, 0), 1)
            nearest = min(nearest, math.hypot(x - ax - along * (bx - ax), y - ay - along * (by - ay)))
        return nearest - width / 2
    return distance


def dot(root, size, color, background=None):
    """A filled circle, size pixels across: the lit dot, a status dot, the end of a bar."""
    return paint(root, size, background, (color, disc(size, size / 2)))


def box(root, size, radius, fill, line=None, thick=1, square=""):
    """A filled box with round corners and, with `line`, an outline. ttk stretches it to any size."""
    layers = [(fill, rounded(size, size, radius, 0, square))]
    if line and line != fill:
        layers = [(line, rounded(size, size, radius, 0, square)),
                  (fill, rounded(size, size, radius, thick, square))]
    return paint(root, size, None, *layers)


def indicators(root, px):
    """Check box and radio button images, one per state.

    A box is a well with a field border. Ticked, it is lit, with a dark mark.
    """
    size, radius = px(14), px(4)
    mark = [(size * x, size * y) for x, y in ((0.24, 0.52), (0.43, 0.71), (0.77, 0.30))]

    def check(border, fill, marked=None):
        layers = [(border, rounded(size, size, radius)), (fill, rounded(size, size, radius, 1))]
        if marked:
            layers.append((marked, stroke(mark, size * 0.14)))
        return paint(root, size, None, *layers)

    def radio(border, fill, marked=None):
        layers = [(border, disc(size, size / 2)), (fill, disc(size, size / 2 - 1))]
        if marked:
            layers.append((marked, disc(size, size * 3 / 14)))
        return paint(root, size, None, *layers)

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


# ---------------------------------------------------------------- widgets

def well(parent):
    """A sunken panel with a hairline border: the frame around a list, log or preview."""
    if MAC:
        return tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=SEP)
    return ttk.Frame(parent, style="Well.TFrame", padding=3)   # keeps what is inside clear of the corners


def wordmark(parent, px, name):
    """The lit dot and the app's name, written the way the app writes it: the left end of the header."""
    frame = ttk.Frame(parent)
    frame.dot = dot(parent, px(8), ACCENT)  # kept here so it is not garbage-collected
    ttk.Label(frame, image=frame.dot).pack(side="left", padx=(0, px(12)))
    ttk.Label(frame, text=name, font=FONT_TITLE).pack(side="left")
    return frame


def pill(canvas, ends, x0, x1, y, thick, color):
    """A bar with round ends on a canvas, from x0 to x1 with its top at y. ends[color] is a dot as thick as the bar."""
    x0, x1 = round(x0), max(round(x1), round(x0) + thick)
    canvas.create_image(x0, y, image=ends[color], anchor="nw")
    canvas.create_image(x1, y, image=ends[color], anchor="ne")
    canvas.create_rectangle(x0 + thick // 2, y, x1 - thick // 2, y + thick, fill=color, width=0)


class Progress(tk.Canvas):
    """A 6px bar with round ends: track with an accent fill. set(done, total) moves it."""

    def __init__(self, parent, px):
        self.thick, self.part = px(6), 0
        super().__init__(parent, width=1, height=self.thick, bg=BG, highlightthickness=0)
        self.ends = {color: dot(parent, self.thick, color) for color in (TRACK, ACCENT)}
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, done, total):
        part = min(max(done / total, 0), 1) if total else 0
        if part != self.part:
            self.part = part
            self.draw()

    def draw(self):
        wide = self.winfo_width()
        self.delete("all")
        pill(self, self.ends, 0, wide, 0, self.thick, TRACK)
        if self.part:
            pill(self, self.ends, 0, wide * self.part, 0, self.thick, ACCENT)


class Slider:
    """Name, rail and value in one row of a grid. The value can also be typed.

    Double-click the rail to reset. Hold Shift while dragging for ten times finer
    steps. The arrow keys move one step. command() is called after each change.
    The mouse wheel is left alone, so a column of sliders can scroll.
    """

    def __init__(self, parent, px, row, name, low, high, start, step, command=None, width=7):
        self.low, self.high, self.start, self.step, self.command = low, high, start, step, command
        self.px, self.value, self.drag = px, start, None
        self.digits = len(f"{step}".split(".")[1]) if isinstance(step, float) else 0
        above = (px(4) if row else 0, 0)
        self.label = ttk.Label(parent, text=name, style="Dim.TLabel")
        self.label.grid(row=row, column=0, sticky="w", padx=(0, px(8)), pady=above)
        self.rail = tk.Canvas(parent, width=px(80), height=px(20), bg=BG, highlightthickness=0,
                              takefocus=1, cursor="hand2")
        self.rail.grid(row=row, column=1, sticky="ew", pady=above)
        parent.columnconfigure(1, weight=1)
        self.text = tk.StringVar()
        self.entry = ttk.Entry(parent, textvariable=self.text, width=width, justify="right", font=FONT)
        self.entry.grid(row=row, column=2, sticky="e", padx=(px(8), 0), pady=above)
        # The thumb is a 12px dot with a ring in the window's color, which lifts it off the rail.
        self.thumb, self.thumb_lit = (
            paint(parent, px(16), None, (BG, disc(px(16), px(16) / 2)), (color, disc(px(16), px(12) / 2)))
            for color in (TEXT, ACCENT))
        self.ends = {color: dot(parent, px(6), color) for color in (TRACK, DIM)}

        self.rail.bind("<Configure>", lambda e: self.draw())
        self.rail.bind("<Button-1>", self.press)
        self.rail.bind("<B1-Motion>", self.move)
        self.rail.bind("<Double-Button-1>", lambda e: self.change(self.start))
        self.rail.bind("<FocusIn>", lambda e: self.draw())
        self.rail.bind("<FocusOut>", lambda e: self.draw())
        for key, way in (("Left", -1), ("Down", -1), ("Right", 1), ("Up", 1)):
            self.rail.bind(f"<{key}>", lambda e, w=way: self.change(self.value + w * self.step))
        for key in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            self.entry.bind(key, lambda e: self.typed())
        self.entry.bind("<Escape>", lambda e: self.show())
        self.show()

    def get(self):
        return self.value

    def set(self, value):
        """Move to a value without calling command."""
        value = min(max(value, self.low), self.high)
        self.value = round(value, self.digits) if self.digits else int(round(value))
        self.show()

    def change(self, value):
        before = self.value
        self.set(value)
        if self.value != before and self.command:
            self.command()

    def limits(self, low, high):
        self.low, self.high = low, high
        self.set(self.value)

    def typed(self):
        try:
            self.change(float(self.text.get().replace(",", ".")))
        except (ValueError, OverflowError):
            pass
        self.show()

    def show(self):
        self.text.set(f"{self.value:.{self.digits}f}")
        self.draw()

    def span(self):
        edge = self.px(8)
        return edge, max(self.rail.winfo_width() - 2 * edge, 1)

    def press(self, event):
        self.rail.focus_set()
        edge, room = self.span()
        at = edge + room * (self.value - self.low) / ((self.high - self.low) or 1)
        if abs(event.x - at) > self.px(8):   # on the rail: jump there. On the thumb: take hold of it.
            self.change(self.low + (event.x - edge) / room * (self.high - self.low))
        self.drag = (event.x, self.value)

    def move(self, event):
        if self.drag is None:
            return
        x, value = self.drag
        value += (event.x - x) / self.span()[1] * (self.high - self.low) * (0.1 if event.state & 1 else 1)
        self.drag = (event.x, min(max(value, self.low), self.high))
        self.change(value)

    def draw(self):
        edge, room = self.span()
        thick = self.px(6)
        middle, top, half = self.px(20) // 2, (self.px(20) - thick) // 2, thick // 2
        x = edge + room * (self.value - self.low) / ((self.high - self.low) or 1)
        self.rail.delete("all")
        pill(self.rail, self.ends, edge - half, edge + room + half, top, thick, TRACK)
        # From zero where the range has a zero inside it, else from the left.
        zero = edge + room * (0 - self.low) / (self.high - self.low) if self.low < 0 < self.high else edge
        pill(self.rail, self.ends, min(zero, x) - half, max(zero, x) + half, top, thick, DIM)
        focused = self.rail.focus_get() is self.rail if self.rail.winfo_exists() else False
        self.rail.create_image(round(x), middle, image=self.thumb_lit if focused else self.thumb)


class ScrollColumn(ttk.Frame):
    """A column that scrolls when it is taller than its space. Put the content in .inside."""

    def __init__(self, parent, px, width):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, width=width, bg=BG, highlightthickness=0, yscrollincrement=1)
        self.bar = ttk.Scrollbar(self, command=self.canvas.yview, style="Column.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True, padx=(0, px(8)))
        self.inside = ttk.Frame(self.canvas)
        item = self.canvas.create_window(0, 0, anchor="nw", window=self.inside)
        self.line = px(16)
        self.inside.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(item, width=e.width))
        top = self.winfo_toplevel()
        top.bind("<MouseWheel>", self.wheel, add="+")
        try:
            top.bind("<TouchpadScroll>", self.touchpad, add="+")   # Tk 9
        except tk.TclError:
            pass

    def over(self, event):
        """Is the pointer on the column, and is there anything to scroll?"""
        widget = event.widget
        if not isinstance(widget, tk.Misc) or self.inside.winfo_height() <= self.canvas.winfo_height():
            return False
        return str(widget).startswith(str(self)) and widget.winfo_class() not in ("Text", "Listbox")

    def wheel(self, event):
        if self.over(event):
            # A Mac with Tk 8.6 reports lines, everything else 120 a notch.
            lines = event.delta if MAC and tk.TkVersion < 8.7 else event.delta / 40
            self.canvas.yview_scroll(int(-lines * self.line), "units")

    def touchpad(self, event):
        if self.over(event):
            down = event.delta & 0xFFFF
            self.canvas.yview_scroll(-(down - 0x10000 if down > 0x7FFF else down), "units")


def dark_titlebar(window):
    """Dark title bar, in the window's own color where Windows 11 allows it."""
    if MAC:
        for command in (("wm", "attributes", window, "-appearance", "darkaqua"),    # Tk 9
                        ("::tk::unsupported::MacWindowStyle", "appearance", window, "darkaqua")):
            try:
                window.tk.call(*command)
                return
            except tk.TclError:
                pass
    if os.name != "nt":
        return
    window.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    on = ctypes.c_int(1)
    for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, new and old builds
        if set_attribute(hwnd, attribute, ctypes.byref(on), ctypes.sizeof(on)) == 0:
            break
    # Windows 11: caption and border color, as 0x00BBGGRR. Older versions refuse these and stay dark.
    for attribute, color in ((35, BG), (34, SEP)):
        value = ctypes.c_int(int(color[5:7] + color[3:5] + color[1:3], 16))
        set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))


# ---------------------------------------------------------------- fonts

def load_fonts():
    """Make the bundled fonts available to this process only."""
    paths = [path for path in (resource("fonts", name) for name in FONT_FILES) if os.path.isfile(path)]
    if os.name == "nt":
        for path in paths:
            ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0)  # FR_PRIVATE
    elif MAC:
        frameworks = "/System/Library/Frameworks/"
        foundation = ctypes.CDLL(frameworks + "CoreFoundation.framework/CoreFoundation")
        text = ctypes.CDLL(frameworks + "CoreText.framework/CoreText")
        make_url = foundation.CFURLCreateFromFileSystemRepresentation
        make_url.restype = ctypes.c_void_p
        make_url.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        register = text.CTFontManagerRegisterFontsForURL
        register.restype = ctypes.c_bool
        register.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        foundation.CFRelease.argtypes = [ctypes.c_void_p]
        for path in paths:
            path = os.fsencode(os.path.realpath(path))   # a link in a built app
            url = make_url(None, path, len(path), False)
            if url:
                register(url, 1, None)  # kCTFontManagerScopeProcess
                foundation.CFRelease(url)


def make_fonts(root, px):
    """Load the bundled fonts, then create the named fonts."""
    load_fonts()
    have = set(tkfont.families(root))

    def first(*names):
        return next((name for name in names if name in have), names[-1])

    def named(face):
        """Windows lists each weight as a family of its own. macOS lists one family,
        but finds a weight when asked for it by its full name."""
        if face in have:
            return True
        if MAC and "Inter Tabular" in have:
            try:
                return tkfont.Font(root=root, family=face, size=-13).actual("family") == "Inter Tabular"
            except tk.TclError:
                pass
        return False
    # The bundled files call themselves "Inter Tabular". Under the name "Inter", Windows
    # would show an Inter installed on the PC instead, whose digits are not fixed-width.
    sans = first("Inter Tabular", "Inter", "Segoe UI", "Helvetica Neue", "DejaVu Sans", "Arial")
    faces = {
        "sans": (sans, "normal"),
        "medium": ("Inter Tabular Medium", "normal") if named("Inter Tabular Medium") else (sans, "normal"),
        "semibold": ("Inter Tabular SemiBold", "normal") if "Inter Tabular SemiBold" in have else (sans, "bold"),
        "mono": (first("JetBrains Mono", "Consolas", "Menlo", "DejaVu Sans Mono", "Courier New"),
                 "normal"),
    }
    existing = tkfont.names(root)
    for name, (face, size) in SIZES.items():
        family, weight = faces[face]
        root.tk.call("font", "configure" if name in existing else "create", name,
                     "-family", family, "-size", -px(size), "-weight", weight)


# ---------------------------------------------------------------- styles

def apply(root, px):
    """px scales a 96-dpi pixel count to the current display."""
    make_fonts(root, px)
    if os.name == "nt":
        try:
            root.iconbitmap(default=resource("icon.ico"))
        except tk.TclError:
            pass  # no icon beside the app: keep the default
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
    st.configure("Head.TLabel", font=FONT_HEAD)
    st.configure("Body.TLabel", font=FONT)
    st.configure("Hint.TLabel", background=PANEL, foreground=DIM, font=FONT)
    st.configure("Sep.TFrame", background=SEP)

    def high(font, frame=0):
        """Padding above and below one line of text that makes a control CONTROL_H high.
        frame: what the control's own border takes at each end."""
        spare = px(CONTROL_H) - tkfont.Font(root=root, name=font, exists=True).metrics("linespace") - 2 * frame
        return max(spare // 2, 0), max(spare - spare // 2, 0)
    # Square corners (macOS) leave ttk's own border and focus ring around the text, a pixel each.
    top, bottom = high(FONT_BUTTON, 2 if MAC else 0)
    press = (px(12), top, px(12), bottom)

    st.configure("TButton", background=BTN, bordercolor=BTN, lightcolor=BTN, darkcolor=BTN,
                 font=FONT_BUTTON, padding=press, width=-6)
    st.map("TButton",
           background=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)],
           foreground=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", DIM), ("pressed", TRACK), ("active", HOVER)],
           lightcolor=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)],
           darkcolor=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)])
    # A quiet button: no box until the pointer is on it.
    st.configure("Quiet.TButton", background=BG, foreground=DIM, bordercolor=BG, lightcolor=BG,
                 darkcolor=BG, padding=(px(8), px(2)), font=FONT_LABEL, width=0)
    st.map("Quiet.TButton", foreground=[("disabled", DIMMER), ("pressed", TEXT), ("active", TEXT)],
           background=[("pressed", TRACK), ("active", BTN)],
           lightcolor=[("pressed", TRACK), ("active", BTN)], darkcolor=[("pressed", TRACK), ("active", BTN)],
           bordercolor=[("focus", DIM), ("pressed", TRACK), ("active", BTN)])
    # Two or more joined buttons, one of them on. The first and the last take
    # First.Segment.Toolbutton and Last.Segment.Toolbutton, for their outer corners.
    st.configure("Segment.Toolbutton", background=BTN, foreground=DIM, bordercolor=BTN, lightcolor=BTN,
                 darkcolor=BTN, font=FONT_BUTTON, padding=press, relief="raised", anchor="center")
    st.map("Segment.Toolbutton", relief=[("selected", "raised")],
           **{option: [("selected", TRACK), ("active", HOVER)]
              for option in ("background", "lightcolor", "darkcolor")},
           foreground=[("disabled", DIMMER), ("selected", TEXT), ("active", TEXT)],
           bordercolor=[("focus", DIM), ("selected", TRACK), ("active", HOVER)])
    st.configure("TMenubutton", background=BTN, bordercolor=BTN, lightcolor=BTN, darkcolor=BTN,
                 font=FONT_BUTTON, arrowcolor=DIM, arrowsize=px(5), padding=press, relief="raised")
    st.map("TMenubutton", background=[("disabled", BG), ("pressed", TRACK), ("active", HOVER)],
           lightcolor=[("active", HOVER)], darkcolor=[("active", HOVER)],
           foreground=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", DIM), ("active", HOVER)])
    st.configure("Accent.TButton", background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                 lightcolor=ACCENT, darkcolor=ACCENT)
    st.map("Accent.TButton",
           background=[("disabled", BG), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)],
           foreground=[("disabled", DIMMER)],
           bordercolor=[("disabled", SEP), ("focus", TEXT), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)],
           lightcolor=[("disabled", BG), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)],
           darkcolor=[("disabled", BG), ("pressed", ACCENT_LOW), ("active", ACCENT_HI)])

    # ttk reads the font of a field from the widget, not from its style.
    for kind in ("TEntry", "TCombobox"):
        root.option_add(f"*{kind}.font", FONT, "widgetDefault")
    top, bottom = high(FONT, 1 if MAC else 0)
    field = (px(8), top, px(8), bottom)
    st.configure("TEntry", bordercolor=FIELD_LINE, lightcolor=PANEL, darkcolor=PANEL,
                 padding=field, placeholderforeground=DIM)
    st.map("TEntry", bordercolor=[("disabled", SEP), ("focus", ACCENT), ("hover", DIM)],
           lightcolor=[("disabled", BG), ("focus", PANEL)], darkcolor=[("disabled", BG)],
           fieldbackground=[("disabled", BG)], foreground=[("disabled", DIMMER)])
    st.configure("TCombobox", background=BTN, bordercolor=FIELD_LINE, arrowcolor=DIM,
                 lightcolor=PANEL, darkcolor=PANEL, padding=field, arrowsize=px(12))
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
    menu = (("background", BTN), ("foreground", TEXT), ("activeBackground", HOVER),
            ("activeForeground", TEXT), ("disabledForeground", DIMMER), ("selectColor", ACCENT),
            ("font", FONT), ("borderWidth", 0), ("activeBorderWidth", 0), ("relief", "flat"))
    for option, value in () if MAC else menu:   # macOS draws menus in its own colors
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

    # A scrollbar in a well, and one beside a column on the window's own ground.
    for style, ground in (("Vertical.TScrollbar", PANEL), ("Column.Vertical.TScrollbar", BG)):
        st.configure(style, gripcount=0, background=TRACK, troughcolor=ground, bordercolor=ground,
                     lightcolor=TRACK, darkcolor=TRACK, arrowcolor=DIM, gripsize=0, arrowsize=px(11))
        st.map(style, background=[("disabled", ground), ("active", FIELD_LINE)],
               lightcolor=[("disabled", ground), ("active", FIELD_LINE)],
               darkcolor=[("disabled", ground), ("active", FIELD_LINE)],
               arrowcolor=[("disabled", ground), ("active", TEXT)])
    st.configure("Sash", background=BG, bordercolor=BG, lightcolor=BG, gripsize=0,
                 sashthickness=px(10))

    # A list sits in a well(), which draws the border, so it has none of its own.
    st.configure("Treeview", background=PANEL, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL,
                 rowheight=px(ROW_H), indicatorsize=px(9))
    # Flat lists have nothing to expand, so drop the space for the arrow.
    st.layout("Flat.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"sticky": "nswe"})]})])
    # A name too long for its column stops short of the next column.
    st.configure("Treeview.Item", padding=(px(2), 0, px(8), 0))
    st.configure("Flat.Treeview.Item", padding=(px(3), 0, px(8), 0))
    st.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)])
    # The header row: muted labels on the well, with a hairline under them.
    if "Nils.heading" not in st.element_names():
        root.nils_heading = tk.PhotoImage(master=root, width=4, height=4)
        root.nils_heading.put(PANEL, to=(0, 0, 4, 3))
        root.nils_heading.put(SEP, to=(0, 3, 4, 4))
        st.element_create("Nils.heading", "image", root.nils_heading, border=(0, 0, 0, 1), sticky="nswe")
    st.layout("Treeview.Heading", [("Nils.heading", {"sticky": "nswe"}), ("Treeheading.padding", {
        "sticky": "nswe", "children": [("Treeheading.image", {"side": "right", "sticky": ""}),
                                       ("Treeheading.text", {"sticky": "we"})]})])
    spare = px(ROW_H) - tkfont.Font(root=root, name=FONT_LABEL, exists=True).metrics("linespace")
    st.configure("Treeview.Heading", foreground=DIM, background=PANEL, font=FONT_LABEL,
                 padding=(px(3), spare // 2, px(3), spare - spare // 2))
    st.map("Treeview.Heading", background=[("active", PANEL)], foreground=[("active", DIM)])

    if not MAC:
        round_corners(root, st, px)


def round_corners(root, st, px):
    """Buttons, fields and wells with round corners, from images that ttk stretches.

    The states are those of the square styles in apply(): a button the pointer is on is
    lighter, a pressed one lighter still, one with the keyboard focus has a muted outline,
    and a field being typed in has an amber one.
    """
    radius, size = px(RADIUS), 2 * px(RADIUS) + px(8)
    made = root.nils_boxes = {}

    def element(name, *states, big=size, **shape):
        """An element drawn as boxes: the first is its resting look, the others are (state..., box)."""
        if name in st.element_names():
            return
        images = [box(root, big, radius, *state[-1], **shape) for state in states]
        made[name] = images
        maps = [(*state[:-1], image) for state, image in zip(states[1:], images[1:])]
        st.element_create(name, "image", images[0], *maps, border=radius, padding=0, sticky="nswe")

    def press(name, **shape):
        element(name, ((BTN,),), ("disabled", (BG, SEP)), ("pressed", (TRACK,)),
                ("focus", "active", (HOVER, DIM)), ("focus", (BTN, DIM)), ("active", (HOVER,)), **shape)
    press("Nils.button")
    element("Nils.accent", ((ACCENT,),), ("disabled", (BG, SEP)), ("pressed", (ACCENT_LOW,)),
            ("focus", "active", (ACCENT_HI, TEXT)), ("focus", (ACCENT, TEXT)), ("active", (ACCENT_HI,)))
    element("Nils.quiet", ((BG,),), ("pressed", (TRACK,)), ("focus", "active", (BTN, DIM)),
            ("focus", (BG, DIM)), ("active", (BTN,)))
    for name, square in (("Nils.segment", "nw ne se sw"), ("Nils.first", "ne se"), ("Nils.last", "nw sw")):
        element(name, ((BTN,),), ("selected", "focus", (TRACK, DIM)), ("selected", (TRACK,)),
                ("focus", "active", (HOVER, DIM)), ("focus", (BTN, DIM)), ("active", (HOVER,)), square=square)
    element("Nils.field", ((PANEL, FIELD_LINE),), ("disabled", (BG, SEP)),
            ("focus", (PANEL, ACCENT, max(px(1.5), 2))), ("hover", (PANEL, DIM)))
    element("Nils.well", ((PANEL, SEP),), big=2 * radius + px(48))

    # The arrow of a dropdown: a small open angle, with its space to the right drawn in.
    wide, high = px(10) + px(10), px(6)
    points = [(wide * x, high * y) for x, y in ((0.10, 0.20), (0.25, 0.80), (0.40, 0.20))]
    if "Nils.arrow" not in st.element_names():
        made["Nils.arrow"] = [paint(root, (wide, high), None, (color, stroke(points, max(px(1.5), 1.5))))
                              for color in (DIM, DIMMER)]
        st.element_create("Nils.arrow", "image", made["Nils.arrow"][0], ("disabled", made["Nils.arrow"][1]),
                          sticky="")

    def label(kind):
        return (f"{kind}.padding", {"sticky": "nswe", "children": [(f"{kind}.label", {"sticky": "nswe"})]})
    for style, name, kind in (("TButton", "Nils.button", "Button"), ("Accent.TButton", "Nils.accent", "Button"),
                              ("Quiet.TButton", "Nils.quiet", "Button"),
                              ("Segment.Toolbutton", "Nils.segment", "Toolbutton"),
                              ("First.Segment.Toolbutton", "Nils.first", "Toolbutton"),
                              ("Last.Segment.Toolbutton", "Nils.last", "Toolbutton")):
        st.layout(style, [(name, {"sticky": "nswe", "children": [label(kind)]})])
    st.layout("TMenubutton", [("Nils.button", {"sticky": "nswe", "children": [
        ("Nils.arrow", {"side": "right", "sticky": ""}),
        ("Menubutton.padding", {"sticky": "we", "children": [
            ("Menubutton.label", {"side": "left", "sticky": ""})]})]})])
    st.layout("TEntry", [("Nils.field", {"sticky": "nswe", "children": [
        ("Entry.padding", {"sticky": "nswe", "children": [("Entry.textarea", {"sticky": "nswe"})]})]})])
    st.layout("TCombobox", [("Nils.field", {"sticky": "nswe", "children": [
        ("Nils.arrow", {"side": "right", "sticky": ""}),
        ("Combobox.padding", {"sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]})]})])
    st.layout("Well.TFrame", [("Nils.well", {"sticky": "nswe"})])
    # What shows outside the round corners is the ground the control stands on.
    for style in ("TButton", "Accent.TButton", "Quiet.TButton", "Segment.Toolbutton", "TMenubutton"):
        st.configure(style, background=BG)
        st.map(style, background=[])

    # The scrollbar's thumb is a round bar, and its arrows have no box.
    wide, thick, long = px(11), px(6), px(24)
    if "Nils.thumb" not in st.element_names():
        def bar(x, y, inside=rounded(thick, long, thick / 2)):
            return inside(x - (wide - thick) / 2, y)
        # With nothing to scroll the bar is disabled, and its thumb is not drawn.
        made["Nils.thumb"] = [paint(root, (wide, long), None, *layers)
                              for layers in ([(TRACK, bar)], [(FIELD_LINE, bar)], [])]
        st.element_create("Nils.thumb", "image", made["Nils.thumb"][0], ("disabled", made["Nils.thumb"][2]),
                          ("pressed", made["Nils.thumb"][1]), ("active", made["Nils.thumb"][1]),
                          border=(0, px(4), 0, px(4)), sticky="nswe")
    st.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.uparrow", {"side": "top", "sticky": ""}),
        ("Vertical.Scrollbar.downarrow", {"side": "bottom", "sticky": ""}),
        ("Nils.thumb", {"sticky": "nswe"})]})])
    for style, ground in (("Vertical.TScrollbar", PANEL), ("Column.Vertical.TScrollbar", BG)):
        st.configure(style, background=ground, lightcolor=ground, darkcolor=ground)
        st.map(style, background=[], lightcolor=[], darkcolor=[],
               arrowcolor=[("disabled", ground), ("active", TEXT)])


def dialog(root, px, title, text, buttons=("OK",), details=""):
    """Modal message in the app's style. Returns the clicked button's text.

    The title is also the headline, unless it is only the app's name. The first
    button is the default (Enter). Escape or closing returns None.
    """
    answer = []
    window = tk.Toplevel(root, bg=BG)
    window.withdraw()
    window.title(title)
    window.transient(root)
    window.resizable(False, False)
    body = ttk.Frame(window, padding=px(24))
    body.pack(fill="both", expand=True)
    if title and not root.title().startswith(title):
        ttk.Label(body, text=title, style="Head.TLabel", wraplength=px(520),
                  justify="left").pack(anchor="w", pady=(0, px(8)))
    ttk.Label(body, text=text, style="Body.TLabel", wraplength=px(520),
              justify="left").pack(anchor="w")

    if details:
        frame = well(body)
        frame.pack(fill="both", pady=(px(12), 0))
        lines = details.count("\n") + 1
        wide = px(560) // max(tkfont.Font(root=root, name=FONT_SMALL, exists=True).measure("0"), 1)
        listing = tk.Text(frame, width=wide, height=min(max(lines * 2, 3), 14), wrap="char",
                          bg=PANEL, fg=DIM, font=FONT_SMALL, relief="flat", borderwidth=0,
                          highlightthickness=0, padx=px(10), pady=px(8), spacing3=px(4),
                          selectbackground=ACCENT, selectforeground=ON_ACCENT)
        bar = ttk.Scrollbar(frame, command=listing.yview)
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
