#!/usr/bin/env python3
"""
gapfill_gui.py  v2.4  -  GUI for rife_gapfill (core v2.0+)

Finds missing and repeated frames, lets you review them, and renders an even
cadence with missing frames interpolated by RIFE.

Build a Windows exe (run in the folder with the .py files, icon.ico and fonts):
    pip install pyinstaller numpy pillow opencv-python-headless
    pyinstaller --onefile --windowed --name RifeGapfill --icon icon.ico
        --add-data "icon.ico;." --add-data "fonts;fonts" gapfill_gui.py
The exe ends up in dist\\RifeGapfill.exe. Put it next to the
rife-ncnn-vulkan folder (or use Download… in the GUI). Settings are saved in
%APPDATA%\\RifeGapfill\\settings.json.

Changes
  2.4  Drop video files or folders from Explorer on the source clips list
       to add them. Folders add the video files directly inside them.
  2.3  The second look: Inter for everything in the window, timecode and file
       names included, with JetBrains Mono only in the log. Neutral dark
       colors, round corners on buttons, fields and lists, and labels and
       status in sentence case.
  2.2  The family look (theme.py), shared with Drive Index: bundled Jost and
       JetBrains Mono, an app icon, the lit dot and a status token in the
       header, drawn check boxes, "Browse…" buttons, text under the progress
       bar, the app's own dialogs, and a layout that scales with the display.
       American spelling throughout.
  2.1  Download button for ffmpeg (Gyan's release essentials build; only
       ffmpeg.exe and ffprobe.exe are kept). One startup offer for whichever
       tools are missing. Tools are also found when running from dist.
  2.0  Review panel: motion timeline, event list with tick boxes, thumbnails
       before/after each event; repeats and random gaps; detection settings
       for the v2 core; re-classify from cached measurements; two-column
       layout.
  1.3  Help text shown in a fixed panel inside the window.
  1.2  Dark theme in Nils-Player style, dark title bar, high-DPI aware.
  1.1  Download button for rife-ncnn-vulkan.
  1.0  First version.
"""

import base64
import glob
import io
import json
import os
import queue
import threading
import time
import urllib.request
import zipfile
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import Image

import rife_gapfill as core
import theme
from theme import (ACCENT, DIM, DIMMER, ERROR, FIELD_LINE, FONT, FONT_DATA, FONT_LABEL,
                   FONT_SMALL, INFO, OK, PANEL, SELECTED, SEP, TEXT, TRACK)

GUI_VERSION = "2.4"

RIFE_API = "https://api.github.com/repos/nihui/rife-ncnn-vulkan/releases/latest"
RIFE_FALLBACK = ("https://github.com/nihui/rife-ncnn-vulkan/releases/download/"
                 "20221029/rife-ncnn-vulkan-20221029-windows.zip")
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FFMPEG_MIRROR_API = "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest"
UA = {"User-Agent": f"RifeGapfill/{GUI_VERSION}"}

FPS_CHOICES = {
    "Same as source (even cadence)": "same",
    "Keep original duration": "keep",
    "Custom": "custom",
}
PRORES_CHOICES = {"ProRes 422": "422", "ProRes 422 HQ": "hq", "ProRes 4444": "4444"}

# Sizes are pixels at 96 dpi; App.px scales them to the display.
WINDOW = (1340, 1000)    # size at first start
SMALLEST = (1290, 950)   # what the layout needs
COLUMN_W = 480           # the settings column
THUMB_W = 240
REPEAT = INFO            # blue: repeated frames. Amber marks missing frames.


HELP = {
    "add": "Add one or more video files, or drop files and folders on the list. All clips in the list are analyzed and rendered with the same settings.",
    "remove": "Remove the selected clips from the list.",
    "clear": "Empty the list.",
    "files": "Clips to process. Drop video files or folders here to add them. Select a clip to show its events in the review panel on the right.",
    "out_source": "Write each result in the same folder as its source clip.",
    "out_folder": "Write all results to the folder next to this option.",
    "outdir": "Output folder used when 'Folder' is selected.",
    "fps": ("Same as source: an even cadence at the source rate. Missing frames make the clip longer, "
            "dropped repeats make it shorter.\n"
            "Keep original duration: the rate changes so the duration stays the same, "
            "e.g. 24 to 25 fps when one frame in 24 was missing.\n"
            "Custom: any rate you type."),
    "fps_custom": "Output frame rate for 'Custom', e.g. 24, 25 or 23.976.",
    "codec": ("ProRes 422: smaller files. ProRes 422 HQ: standard for editing and grading. "
              "ProRes 4444: full chroma resolution, largest files. Audio is not included."),
    "rife": "Path to rife-ncnn-vulkan.exe. Found automatically when it sits next to this program.",
    "download": "Download the latest rife-ncnn-vulkan for Windows from GitHub (nihui/rife-ncnn-vulkan) and set it up. A few hundred MB.",
    "model": "RIFE model. rife-v4.6 is the newest and usually the best. A v4 model is needed to fill gaps of more than one frame.",
    "ffmpeg": "Path to ffmpeg.exe. ffprobe.exe must be in the same folder. Found automatically on PATH, in the WinGet install folder, or where Download… put it.",
    "download_ffmpeg": ("Download ffmpeg and ffprobe (Gyan's release essentials build for Windows, about 110 MB) and set them up. "
                        "Only ffmpeg.exe and ffprobe.exe are kept, in an 'ffmpeg' folder next to this program."),
    "browse": "Choose the file or folder.",
    "gap_ratio": ("How much longer than expected a frame step must be to count as a gap. 2.0 means exactly one "
                  "frame missing; the default 1.5 sits halfway. Lower finds more but risks false hits."),
    "min_conf": ("Events with at least this confidence (0 to 1) are ticked automatically. The rest are listed "
                 "unticked for you to check. Default 0.5."),
    "max_insert": "Longest gap that is filled, in frames. Longer gaps are listed but left alone: interpolation over many frames rarely looks right.",
    "repeats": "Find repeated frames (a frame shown twice) and drop them. Only judged where there is motion on both sides; in a still shot a repeat is invisible.",
    "periodic": ("Look for a regular pattern, e.g. one frame missing every 24 in AI video. When one is found, "
                 "borderline steps on the grid are accepted too."),
    "fill_static": "On a periodic grid, also insert frames in still shots, where the gap can't be measured, so the timing stays even.",
    "period": "Leave blank to detect the pattern automatically. Type a number to force a known period, e.g. 24.",
    "analyze": ("Measure motion in every clip and list the events. Changing the detection settings and clicking "
                "Analyze again reuses the measurements, so it is instant."),
    "render": "Render every clip with the ticked events: repeats dropped, missing frames interpolated, ProRes at an even cadence. Clips not yet analyzed are analyzed first.",
    "cancel": "Stop the current job. A half-written output file is deleted. Only while a job is running.",
    "log": "Results and progress for each clip.",
    "timeline": ("Motion of each frame step compared with what was expected (1 = normal). Amber marks: missing frames. "
                 "Blue marks: repeated frames. Gray marks: cuts. The dashed line is the gap threshold. Click to jump to the nearest event."),
    "events": ("Events in the selected clip. Click a check box to tick or untick an event. Ticked events are "
               "applied when rendering. Select a row to see the frames around it. Space toggles the selected rows."),
    "all": "Tick every missing-frame and repeat event in this clip.",
    "none": "Untick every event in this clip.",
    "auto": "Tick events at or above the auto-apply confidence, untick the rest.",
    "thumbs": ("Frames around the selected event, in source order. For a gap, motion jumps between the middle and right "
               "frames. For a repeat, the middle frame is the same as the left one."),
}


# ------------------------------------------------------------------ tool downloads

def exe_name(name):
    return name + (".exe" if os.name == "nt" else "")


def find_rife():
    return core.find_tool("rife-ncnn-vulkan")


def download_dir():
    """Next to the exe/script if writable, else %LOCALAPPDATA%\\RifeGapfill."""
    d = core.app_dir()
    try:
        probe = os.path.join(d, ".write_test")
        with open(probe, "w"):
            pass
        os.remove(probe)
        return d
    except OSError:
        os.makedirs(core.tools_dir(), exist_ok=True)
        return core.tools_dir()


def github_asset(api, suffix):
    """(name, url, size) of the first asset ending with suffix in a GitHub release, or None."""
    try:
        req = urllib.request.Request(api, headers={**UA, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.load(r)
        for a in rel.get("assets", []):
            if a["name"].endswith(suffix):
                return a["name"], a["browser_download_url"], int(a.get("size") or 0)
    except Exception:
        pass
    return None


def fetch(url, path, log, progress, cancel, size=0):
    """Download url to path with progress; returns bytes downloaded."""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or size or 0)
        got = 0
        while True:
            if cancel():
                raise core.Cancelled()
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            progress(got, total)   # 0: the server did not say how much
    log(f"  {got / 1e6:.0f} MB downloaded")
    return got


def safe_members(z, dest):
    """Zip members, refusing any path that would land outside dest."""
    root = os.path.realpath(dest)
    for m in z.infolist():
        target = os.path.realpath(os.path.join(dest, m.filename))
        if not (target == root or target.startswith(root + os.sep)):
            raise core.GapfillError(f"unsafe path in zip: {m.filename}")
    return z.infolist()


def download_rife(dest, log, progress, cancel):
    found = github_asset(RIFE_API, "-windows.zip")
    name, url, size = found or (os.path.basename(RIFE_FALLBACK), RIFE_FALLBACK, 0)
    log(f"Downloading {name}")
    log(f"  from {url}")
    part = os.path.join(dest, name + ".part")
    try:
        fetch(url, part, log, progress, cancel, size)
        log("  extracting…")
        with zipfile.ZipFile(part) as z:
            safe_members(z, dest)
            z.extractall(dest)
    finally:
        if os.path.exists(part):
            os.remove(part)
    hits = sorted(glob.glob(os.path.join(dest, "rife-ncnn-vulkan*", exe_name("rife-ncnn-vulkan"))))
    if not hits:
        raise core.GapfillError("download finished but rife-ncnn-vulkan.exe was not found")
    log(f"  RIFE ready: {hits[-1]}")
    return hits[-1]


def download_ffmpeg(dest, log, progress, cancel):
    """Gyan's release essentials build; only ffmpeg.exe and ffprobe.exe are kept,
    in <dest>\\ffmpeg\\."""
    sources = [("ffmpeg-release-essentials.zip", FFMPEG_URL, 0)]
    mirror = github_asset(FFMPEG_MIRROR_API, "essentials_build.zip")
    if mirror:
        sources.append(mirror)
    out_dir = os.path.join(dest, "ffmpeg")
    last = None
    for name, url, size in sources:
        log(f"Downloading {name}")
        log(f"  from {url}")
        part = os.path.join(dest, "ffmpeg-download.zip.part")
        try:
            fetch(url, part, log, progress, cancel, size)
            log("  extracting ffmpeg.exe and ffprobe.exe…")
            os.makedirs(out_dir, exist_ok=True)
            wanted = {exe_name("ffmpeg"), exe_name("ffprobe"), "LICENSE", "LICENSE.txt"}
            got = set()
            with zipfile.ZipFile(part) as z:
                for m in safe_members(z, dest):
                    base = os.path.basename(m.filename)
                    parent = os.path.basename(os.path.dirname(m.filename))
                    if base in wanted and (parent == "bin" or base.startswith("LICENSE")) and not m.is_dir():
                        with z.open(m) as src, open(os.path.join(out_dir, base), "wb") as dst:
                            while True:
                                b = src.read(1 << 20)
                                if not b:
                                    break
                                dst.write(b)
                        got.add(base)
            if exe_name("ffmpeg") in got and exe_name("ffprobe") in got:
                path = os.path.join(out_dir, exe_name("ffmpeg"))
                log(f"  ffmpeg ready: {path}")
                return path
            last = core.GapfillError("ffmpeg.exe / ffprobe.exe not found in the download")
        except core.Cancelled:
            raise
        except Exception as e:
            last = e
            log(f"  failed: {e}")
        finally:
            if os.path.exists(part):
                os.remove(part)
    raise core.GapfillError(f"ffmpeg download failed: {last}")


# ------------------------------------------------------------------ settings

def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "RifeGapfill")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")


# ------------------------------------------------------------------ window

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".mxf")


class FileDrop:
    """Files dropped from Explorer onto a window (WM_DROPFILES). Windows only; elsewhere it does nothing.

    The window procedure is subclassed through comctl32. The callback only queues
    the paths; they are handed to `on_drop` from Tk's event loop.
    """

    def __init__(self, widgets, on_drop):
        self.on_drop = on_drop
        self.pending = []
        self.widget = widgets[0]
        try:
            import ctypes
            from ctypes import wintypes
        except ImportError:
            return
        if os.name != "nt":
            return
        WM_DROPFILES = 0x0233
        shell32, comctl32 = ctypes.windll.shell32, ctypes.windll.comctl32
        LRESULT = ctypes.c_ssize_t
        SUBCLASSPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                          wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t)
        comctl32.SetWindowSubclass.argtypes = (wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t)
        comctl32.DefSubclassProc.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        comctl32.DefSubclassProc.restype = LRESULT
        shell32.DragQueryFileW.argtypes = (wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT)
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = (wintypes.HANDLE,)
        shell32.DragAcceptFiles.argtypes = (wintypes.HWND, wintypes.BOOL)

        def proc(hwnd, msg, wparam, lparam, uid, data):
            if msg == WM_DROPFILES:
                paths = []
                for i in range(shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)):
                    n = shell32.DragQueryFileW(wparam, i, None, 0) + 1
                    buf = ctypes.create_unicode_buffer(n)
                    shell32.DragQueryFileW(wparam, i, buf, n)
                    paths.append(buf.value)
                shell32.DragFinish(wparam)
                self.pending.append(paths)
                return 0
            return comctl32.DefSubclassProc(hwnd, msg, wparam, lparam)

        self.proc = SUBCLASSPROC(proc)  # kept alive for as long as the windows are
        for w in widgets:
            w.update_idletasks()
            hwnd = w.winfo_id()
            if comctl32.SetWindowSubclass(hwnd, self.proc, 1, 0):
                shell32.DragAcceptFiles(hwnd, True)
        self.poll()

    def poll(self):
        while self.pending:
            self.on_drop(self.pending.pop(0))
        self.widget.after(100, self.poll)


def set_dpi_awareness():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def fit(root):
    """(scale, x, y, width, height): the scale for 96-dpi sizes and the screen area a window may fill.

    The scale is the display's own, or as much smaller as it takes for the
    window to fit on the screen.
    """
    dpi = root.winfo_fpixels("1i") / 96
    x, y, wide, high = 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        area = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0):  # SPI_GETWORKAREA
            x, y, wide, high = area.left, area.top, area.right - area.left, area.bottom - area.top
    wide, high = wide - round(16 * dpi), high - round(44 * dpi)   # window frame and title bar
    scale = max(min(dpi, wide / SMALLEST[0], high / SMALLEST[1]), 0.75)
    return scale, x, y, wide, high


def clock(seconds):
    """Seconds as m:ss."""
    return "%d:%02d" % divmod(round(seconds), 60)


class HelpBar:
    """Fixed help panel inside the window. Shows the text for the control
    under the mouse; falls back to a short hint."""

    DEFAULT = "Hover over a control to see what it does."

    def __init__(self, parent, px):
        self.frame = theme.well(parent)
        self.label = tk.Label(self.frame, text=self.DEFAULT, justify="left", anchor="nw", bg=PANEL,
                              fg=DIM, font=FONT_SMALL, padx=px(12), pady=px(8), height=5)
        self.label.pack(fill="both", expand=True)
        self.label.bind("<Configure>",
                        lambda e: self.label.configure(wraplength=max(px(200), e.width - px(26))))
        self.job = None

    def attach(self, widget, key):
        text = HELP.get(key, key).replace("\n\n", "\n")
        widget.bind("<Enter>", lambda e: self.show(text), add="+")
        widget.bind("<Leave>", lambda e: self.schedule_reset(), add="+")

    def show(self, text):
        if self.job:
            self.label.after_cancel(self.job)
            self.job = None
        self.label.configure(text=text, fg=TEXT)

    def schedule_reset(self):
        if self.job:
            self.label.after_cancel(self.job)
        self.job = self.label.after(150, self.reset)

    def reset(self):
        self.job = None
        self.label.configure(text=self.DEFAULT, fg=DIM)


_help_bar = None


def tip(widget, key):
    if _help_bar:
        _help_bar.attach(widget, key)
    return widget


def png_photo(arr):
    """numpy RGB -> tk.PhotoImage without ImageTk."""
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"RIFE Gapfill v{GUI_VERSION}")
        scale, x, y, wide, high = fit(root)
        self.px = lambda n: int(n * scale + 0.5)
        theme.apply(root, self.px)
        # The event list has a check box where a tree would have its arrow.
        ttk.Style(root).configure("Flat.Treeview.Item", padding=(self.px(8), 0, 0, 0))
        self.q = queue.Queue()
        self.worker = None
        self.cancel_flag = threading.Event()
        self.files = []
        self.results = {}          # path -> analysis
        self.current = None        # path shown in the review panel
        self.sel_event = None
        self.thumb_token = 0
        self.unit = "frames"       # what the progress bar counts
        self.step_start = self.job_start = time.monotonic()

        s = self.load_settings()
        rife = s.get("rife") or ""
        if not os.path.isfile(rife):
            rife = find_rife()
        self.v_rife = tk.StringVar(value=rife)
        ff = s.get("ffmpeg") or ""
        if not os.path.isfile(ff):
            ff = core.find_tool("ffmpeg")
        self.v_ffmpeg = tk.StringVar(value=ff)
        self.v_model = tk.StringVar(value=s.get("model", "rife-v4.6"))
        self.v_outmode = tk.StringVar(value=s.get("outmode", "source"))
        self.v_outdir = tk.StringVar(value=s.get("outdir", ""))
        fps = s.get("fps2", "Same as source (even cadence)")
        self.v_fps = tk.StringVar(value=fps if fps in FPS_CHOICES else "Same as source (even cadence)")
        self.v_fps_custom = tk.StringVar(value=s.get("fps_custom", "25"))
        self.v_prores = tk.StringVar(value=s.get("prores", "ProRes 422 HQ"))
        self.v_gap = tk.StringVar(value=str(s.get("gap_ratio", 1.5)))
        self.v_minconf = tk.StringVar(value=str(s.get("min_conf", 0.5)))
        self.v_maxins = tk.StringVar(value=str(s.get("max_insert", 3)))
        self.v_repeats = tk.BooleanVar(value=s.get("repeats", True))
        self.v_periodic = tk.BooleanVar(value=s.get("periodic", True))
        self.v_fillstatic = tk.BooleanVar(value=s.get("fill_static", True))
        self.v_period = tk.StringVar(value="")
        self.v_clip = tk.StringVar()
        self.v_summary = tk.StringVar()
        self.v_count = tk.StringVar()
        self.v_progress = tk.StringVar(value="No job running")
        self.v_percent = tk.StringVar()

        self.build()
        self.show_review()
        self.refresh_models()
        width, height = min(self.px(WINDOW[0]), wide), min(self.px(WINDOW[1]), high)
        root.geometry(f"{width}x{height}+{x + (wide - width) // 2}+{y + (high - height) // 2}")
        root.minsize(min(self.px(SMALLEST[0]), wide), min(self.px(SMALLEST[1]), high))
        theme.dark_titlebar(root)
        self.root.after(100, self.poll)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        missing = [t for t, v in (("rife", self.v_rife), ("ffmpeg", self.v_ffmpeg)) if not v.get()]
        if missing:
            self.root.after(400, lambda: self.offer_download(missing, startup=True))

    # ------------------------------------------------------------- layout
    def section(self, parent, row, title):
        """A section label. Returns the frame for the section's rows."""
        px = self.px
        head = ttk.Frame(parent)
        head.grid(row=row, column=0, sticky="ew", pady=(px(16) if row else 0, px(8)))
        ttk.Label(head, text=title, style="Section.TLabel").grid(row=0, column=0, sticky="w")
        body = ttk.Frame(parent)
        body.grid(row=row + 1, column=0, sticky="nsew")
        return body

    def build(self):
        global _help_bar
        px = self.px
        edge = px(16)

        top = ttk.Frame(self.root, padding=(edge, 0), height=px(theme.BAR_H))
        top.pack(fill="x")
        top.pack_propagate(False)
        theme.wordmark(top, px, "RIFE Gapfill").pack(side="left")
        ttk.Label(top, text=f"v{GUI_VERSION} · core v{core.VERSION}", style="Version.TLabel").pack(
            side="left", padx=(px(12), 0))
        self.token = ttk.Label(top, text="Ready", style="Token.TLabel")
        self.token.pack(side="right")
        tk.Frame(self.root, bg=SEP, height=1).pack(fill="x")

        main = ttk.Frame(self.root, padding=(edge, px(12), edge, edge))
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, minsize=px(COLUMN_W))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)
        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, px(24)))
        left.columnconfigure(0, weight=1)
        _help_bar = self.help = HelpBar(left, px)
        right = ttk.Frame(main)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)

        self.build_left(left)
        self.build_right(right)

    def build_left(self, left):
        px = self.px
        pad = px(8)

        # source clips
        ff = self.section(left, 0, "Source clips")
        ff.columnconfigure(0, weight=1)
        lbf = theme.well(ff)
        lbf.grid(row=0, column=0, rowspan=3, sticky="nsew")
        lbf.columnconfigure(0, weight=1)
        lbf.rowconfigure(0, weight=1)
        self.lb = tk.Listbox(lbf, height=4, selectmode="extended", bg=PANEL, fg=TEXT,
                             selectbackground=SELECTED, selectforeground=TEXT,
                             highlightthickness=0, borderwidth=0, activestyle="none",
                             font=FONT, exportselection=False)
        self.lb.grid(row=0, column=0, sticky="nsew", padx=px(6), pady=px(4))
        sb = ttk.Scrollbar(lbf, orient="vertical", command=self.lb.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.bind("<<ListboxSelect>>", lambda e: self.on_clip_select())
        tip(self.lb, "files")
        self.drop = FileDrop((lbf, self.lb), self.drop_files)
        for row, (text, command, key) in enumerate((("Add…", self.add_files, "add"),
                                                    ("Remove", self.remove_files, "remove"),
                                                    ("Clear", self.clear_files, "clear"))):
            tip(ttk.Button(ff, text=text, command=command), key).grid(
                row=row, column=1, sticky="ew", padx=(pad, 0), pady=(pad if row else 0, 0))

        # output
        of = self.section(left, 2, "Output")
        of.columnconfigure(3, weight=1)
        tip(ttk.Radiobutton(of, text="Next to source", variable=self.v_outmode, value="source"),
            "out_source").grid(row=0, column=0, columnspan=2, sticky="w")
        tip(ttk.Radiobutton(of, text="Folder", variable=self.v_outmode, value="folder"),
            "out_folder").grid(row=0, column=2, sticky="w", padx=(px(16), pad))
        tip(ttk.Entry(of, textvariable=self.v_outdir, width=10), "outdir").grid(row=0, column=3, sticky="ew")
        tip(ttk.Button(of, text="Browse…", command=self.pick_outdir), "browse").grid(
            row=0, column=4, sticky="ew", padx=(pad, 0))
        ttk.Label(of, text="Frame rate", style="Dim.TLabel").grid(row=1, column=0, sticky="w", pady=(pad, 0))
        cb = tip(ttk.Combobox(of, textvariable=self.v_fps, values=list(FPS_CHOICES),
                              state="readonly", width=29), "fps")
        cb.grid(row=1, column=1, columnspan=3, sticky="w", pady=(pad, 0), padx=(px(12), 0))
        cb.bind("<<ComboboxSelected>>", lambda e: self.update_custom())
        self.e_custom = tip(ttk.Entry(of, textvariable=self.v_fps_custom, width=7), "fps_custom")
        self.e_custom.grid(row=1, column=4, sticky="ew", pady=(pad, 0), padx=(pad, 0))
        self.update_custom()
        ttk.Label(of, text="Codec", style="Dim.TLabel").grid(row=2, column=0, sticky="w", pady=(pad, 0))
        tip(ttk.Combobox(of, textvariable=self.v_prores, values=list(PRORES_CHOICES),
                         state="readonly", width=29), "codec").grid(
            row=2, column=1, columnspan=3, sticky="w", pady=(pad, 0), padx=(px(12), 0))

        # tools
        tf = self.section(left, 4, "Tools")
        tf.columnconfigure(1, weight=1)
        ttk.Label(tf, text="RIFE", style="Dim.TLabel").grid(row=0, column=0, sticky="w")
        tip(ttk.Entry(tf, textvariable=self.v_rife, width=10), "rife").grid(
            row=0, column=1, sticky="ew", padx=(px(12), 0))
        tip(ttk.Button(tf, text="Browse…", command=self.pick_rife), "browse").grid(row=0, column=2, padx=(pad, 0))
        self.b_dl = tip(ttk.Button(tf, text="Download…", command=lambda: self.offer_download(["rife"])), "download")
        self.b_dl.grid(row=0, column=3, padx=(pad, 0))
        ttk.Label(tf, text="Model", style="Dim.TLabel").grid(row=1, column=0, sticky="w", pady=(pad, 0))
        self.cb_model = tip(ttk.Combobox(tf, textvariable=self.v_model, width=16), "model")
        self.cb_model.grid(row=1, column=1, sticky="w", padx=(px(12), 0), pady=(pad, 0))
        ttk.Label(tf, text="ffmpeg", style="Dim.TLabel").grid(row=2, column=0, sticky="w", pady=(pad, 0))
        tip(ttk.Entry(tf, textvariable=self.v_ffmpeg, width=10), "ffmpeg").grid(
            row=2, column=1, sticky="ew", padx=(px(12), 0), pady=(pad, 0))
        tip(ttk.Button(tf, text="Browse…", command=self.pick_ffmpeg), "browse").grid(
            row=2, column=2, padx=(pad, 0), pady=(pad, 0))
        self.b_dlff = tip(ttk.Button(tf, text="Download…", command=lambda: self.offer_download(["ffmpeg"])),
                          "download_ffmpeg")
        self.b_dlff.grid(row=2, column=3, padx=(pad, 0), pady=(pad, 0))

        # detection
        df = self.section(left, 6, "Detection")
        fields = [("Gap threshold", self.v_gap, "gap_ratio", "×"),
                  ("Auto-apply from", self.v_minconf, "min_conf", "conf"),
                  ("Fill gaps up to", self.v_maxins, "max_insert", "frames"),
                  ("Period", self.v_period, "period", "auto")]
        for k, (lab, var, key, unit) in enumerate(fields):
            r, c = divmod(k, 2)
            above = (pad if r else 0, 0)
            tip(ttk.Label(df, text=lab, style="Dim.TLabel"), key).grid(
                row=r, column=c * 3, sticky="w", padx=(px(16) if c else 0, pad), pady=above)
            tip(ttk.Entry(df, textvariable=var, width=5), key).grid(row=r, column=c * 3 + 1, sticky="w", pady=above)
            ttk.Label(df, text=unit, style="Status.TLabel").grid(
                row=r, column=c * 3 + 2, sticky="w", padx=(px(6), 0), pady=above)
        chk = ttk.Frame(df)
        chk.grid(row=2, column=0, columnspan=6, sticky="w", pady=(px(12), 0))
        tip(ttk.Checkbutton(chk, text="Repeats", variable=self.v_repeats), "repeats").pack(side="left")
        tip(ttk.Checkbutton(chk, text="Periodic grid", variable=self.v_periodic), "periodic").pack(
            side="left", padx=(px(16), 0))
        tip(ttk.Checkbutton(chk, text="Fill stills", variable=self.v_fillstatic), "fill_static").pack(
            side="left", padx=(px(16), 0))

        # help, actions, progress, log
        self.help.frame.grid(row=8, column=0, sticky="ew", pady=(px(16), 0))
        af = ttk.Frame(left)
        af.grid(row=9, column=0, sticky="ew", pady=(px(12), 0))
        self.b_an = tip(ttk.Button(af, text="Analyze", command=lambda: self.start(False)), "analyze")
        self.b_an.pack(side="left")
        self.b_go = tip(ttk.Button(af, text="Render", style="Accent.TButton",
                                   command=lambda: self.start(True)), "render")
        self.b_go.pack(side="left", padx=pad)
        self.b_cancel = tip(ttk.Button(af, text="Cancel", command=self.cancel, state="disabled"), "cancel")
        self.b_cancel.pack(side="left")
        self.bar = theme.Progress(left, px)
        self.bar.grid(row=10, column=0, sticky="ew", pady=(px(12), 0))
        pf = ttk.Frame(left)
        pf.grid(row=11, column=0, sticky="ew", pady=(px(4), 0))
        ttk.Label(pf, textvariable=self.v_progress, style="Status.TLabel").pack(side="left")
        ttk.Label(pf, textvariable=self.v_percent, style="Status.TLabel").pack(side="right")
        lf = theme.well(left)
        lf.grid(row=12, column=0, sticky="nsew", pady=(pad, 0))
        lf.rowconfigure(0, weight=1)
        lf.columnconfigure(0, weight=1)
        self.log = tk.Text(lf, height=3, width=40, bg=PANEL, fg=DIM, insertbackground=TEXT,
                           selectbackground=TRACK, selectforeground=TEXT, borderwidth=0,
                           highlightthickness=0, font=FONT_DATA, padx=px(12), pady=px(8),
                           spacing1=px(2), wrap="word", state="disabled")
        self.log.grid(row=0, column=0, sticky="nsew")
        lsb = ttk.Scrollbar(lf, orient="vertical", command=self.log.yview)
        lsb.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=lsb.set)
        self.log.tag_configure("err", foreground=ERROR)
        self.log.tag_configure("ok", foreground=OK)
        self.log.tag_configure("head", foreground=TEXT)
        tip(self.log, "log")
        left.rowconfigure(12, weight=1)

    def build_right(self, right):
        px = self.px
        pad = px(8)
        rv = self.section(right, 0, "Review")
        rv.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        hdr = ttk.Frame(rv)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.columnconfigure(0, weight=1)
        ttk.Label(hdr, textvariable=self.v_clip).grid(row=0, column=0, sticky="w")
        ttk.Label(hdr, textvariable=self.v_count, style="Dim.TLabel").grid(row=0, column=1, sticky="e")
        ttk.Label(rv, textvariable=self.v_summary, style="Dim.TLabel", justify="left").grid(
            row=1, column=0, sticky="w", pady=(px(4), pad))

        cf = theme.well(rv)
        cf.grid(row=2, column=0, sticky="ew")
        self.canvas = tk.Canvas(cf, height=px(120), bg=PANEL, highlightthickness=0, borderwidth=0,
                                cursor="hand2")
        self.canvas.pack(fill="x", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw_timeline())
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        tip(self.canvas, "timeline")

        tf = theme.well(rv)
        tf.grid(row=3, column=0, sticky="nsew", pady=(pad, 0))
        rv.rowconfigure(3, weight=1)
        tf.columnconfigure(0, weight=1)
        tf.rowconfigure(0, weight=1)
        cols = ("frame", "tc", "type", "conf", "note")
        self.tree = ttk.Treeview(tf, columns=cols, show="tree headings", selectmode="extended",
                                 height=6, style="Flat.Treeview")
        self.tree.column("#0", width=px(30), minwidth=px(30), stretch=False)   # the check box
        for c, txt, w, anc in (("frame", "Frame", 64, "e"), ("tc", "Timecode", 112, "w"),
                               ("type", "Type", 160, "w"), ("conf", "Conf", 56, "e"),
                               ("note", "Note", 300, "w")):
            self.tree.heading(c, text=txt, anchor=anc)
            self.tree.column(c, width=px(w), minwidth=px(w if c != "note" else 120), anchor=anc,
                             stretch=(c == "note"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        tsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        tsb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=tsb.set)
        self.tree.tag_configure("off", foreground=DIM)
        self.tree.tag_configure("cut", foreground=DIMMER)
        self.tree.tag_configure("rep", foreground=REPEAT)
        self.tree.bind("<Button-1>", self.on_tree_click, add="+")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_event_select())
        self.tree.bind("<space>", lambda e: (self.toggle_selected(), "break")[1])
        tip(self.tree, "events")

        bf = ttk.Frame(rv)
        bf.grid(row=4, column=0, sticky="ew", pady=(pad, 0))
        self.b_all = tip(ttk.Button(bf, text="Tick all", command=lambda: self.set_ticks("all")), "all")
        self.b_all.pack(side="left")
        self.b_none = tip(ttk.Button(bf, text="Untick all", command=lambda: self.set_ticks("none")), "none")
        self.b_none.pack(side="left", padx=pad)
        self.b_auto = tip(ttk.Button(bf, text="Tick by confidence", command=lambda: self.set_ticks("auto")),
                          "auto")
        self.b_auto.pack(side="left")

        th = ttk.Frame(rv)
        th.grid(row=5, column=0, sticky="ew", pady=(px(12), 0))
        self.thumb_w = px(THUMB_W)
        self.thumb_h = self.thumb_w * 9 // 16
        self.thumb_labels, self.thumb_caps = [], []
        for k in range(3):
            fr = theme.well(th)
            fr.grid(row=0, column=k, padx=(pad if k else 0, 0), sticky="nw")
            lab = tk.Label(fr, bg=PANEL, fg=DIM, font=FONT, compound="center",
                           wraplength=self.thumb_w - px(32), width=self.thumb_w, height=self.thumb_h,
                           bd=0, highlightthickness=0)
            lab.pack()
            cap = tk.Label(fr, text="", bg=PANEL, fg=DIM, font=FONT_SMALL, anchor="w", padx=px(8), pady=px(4))
            cap.pack(fill="x")
            tip(lab, "thumbs")
            self.thumb_labels.append(lab)
            self.thumb_caps.append(cap)
        self.clear_thumbs()

    def ask(self, title, text, buttons=("OK",), details=""):
        """A message in the app's own dialog. Returns the text of the button that was clicked."""
        return theme.dialog(self.root, self.px, title, text, buttons, details)

    # ------------------------------------------------------------ review
    def an(self):
        return self.results.get(self.current) if self.current else None

    def on_clip_select(self):
        sel = self.lb.curselection()
        if not sel:
            return
        self.current = self.files[sel[0]]
        self.show_review()

    def show_review(self):
        an = self.an()
        self.tree.delete(*self.tree.get_children())
        self.sel_event = None
        self.clear_thumbs()
        # The summary always takes two lines, so the list below it stays put.
        if not self.current:
            self.v_clip.set("No clip selected")
            self.v_summary.set("Add clips and click Analyze.\n")
            self.v_count.set("")
        elif not an:
            self.v_clip.set(os.path.basename(self.current))
            self.v_summary.set("Not analyzed yet. Click Analyze.\n")
            self.v_count.set("")
        else:
            self.v_clip.set(os.path.basename(self.current))
            for idx, e in enumerate(an["events"]):
                self.tree.insert("", "end", iid=str(idx), **self.row(an, e))
            self.update_summary()
        self.draw_timeline()

    def row(self, an, e):
        """Check box, cells and color of one event in the list."""
        tc = core.frames_to_tc(e.frame, an["fps"], an["info"].get("timecode"))
        conf = "" if e.kind == "cut" else f"{e.conf:.2f}"
        note = e.note + (" · on grid" if e.grid else "")
        if e.kind in ("cut", "long"):
            tags = ("cut",)
        elif not e.apply:
            tags = ("off",)
        else:
            tags = ("rep",) if e.kind == "repeat" else ()
        box = theme.tick(self.root, e.apply) if e.kind in ("missing", "repeat") else ""
        return {"image": box, "values": (e.frame, tc, e.label(), conf, note), "tags": tags}

    def update_summary(self):
        an = self.an()
        if not an:
            return
        ev = an["events"]
        on = [e for e in ev if e.apply]
        ins = sum(e.count for e in on if e.kind == "missing")
        rep = sum(1 for e in on if e.kind == "repeat")
        text = core.summary(an).replace("\n  ", "\n")
        self.v_summary.set(text if "\n" in text else text + "\n")
        self.v_count.set(f"{an['n']:,} to {core.out_count(an):,} frames · +{ins} interpolated · -{rep} repeats")

    def refresh_row(self, idx):
        an = self.an()
        self.tree.item(str(idx), **self.row(an, an["events"][idx]))

    def on_tree_click(self, ev):
        """A click on a check box ticks or unticks that event."""
        if self.tree.identify_region(ev.x, ev.y) != "tree":
            return
        row = self.tree.identify_row(ev.y)
        if row:
            self.toggle([int(row)])
            return "break"

    def toggle_selected(self):
        self.toggle([int(i) for i in self.tree.selection()])

    def toggle(self, idxs):
        an = self.an()
        if not an or (self.worker and self.worker.is_alive()):
            return
        for i in idxs:
            e = an["events"][i]
            if e.kind in ("missing", "repeat"):
                e.apply = not e.apply
                self.refresh_row(i)
        self.update_summary()
        self.draw_timeline()

    def set_ticks(self, mode):
        an = self.an()
        if not an or (self.worker and self.worker.is_alive()):
            return
        try:
            mc = float(self.v_minconf.get())
        except ValueError:
            mc = 0.5
        for i, e in enumerate(an["events"]):
            if e.kind not in ("missing", "repeat"):
                continue
            e.apply = mode == "all" or (mode == "auto" and e.conf >= mc)
            self.refresh_row(i)
        self.update_summary()
        self.draw_timeline()

    def on_event_select(self):
        sel = self.tree.selection()
        an = self.an()
        if not sel or not an:
            return
        self.sel_event = int(sel[0])
        self.draw_timeline()
        self.load_thumbs(an, an["events"][self.sel_event])

    def select_event(self, idx):
        self.tree.selection_set(str(idx))
        self.tree.focus(str(idx))

        def center():
            kids = self.tree.get_children()
            if kids:
                self.tree.yview_moveto(max(0.0, (idx - 6) / len(kids)))
        self.root.after_idle(center)

    # timeline -------------------------------------------------------
    def tl_geom(self):
        w = max(self.canvas.winfo_width(), 100)
        h = max(self.canvas.winfo_height(), 60)
        return w, h, self.px(10), self.px(10)

    def draw_timeline(self):
        c = self.canvas
        c.delete("all")
        an = self.an()
        w, h, mx, my = self.tl_geom()
        if not an:
            c.create_text(w // 2, h // 2, text="The motion timeline appears here after analysis.",
                          fill=DIM, font=FONT)
            return
        px = self.px
        n = max(an["n"], 2)
        top, bot = my + px(14), h - my
        ymax = 4.0

        def X(i):
            return mx + (w - 2 * mx) * i / (n - 1)

        def Y(r):
            return bot - (bot - top) * min(r, ymax) / ymax

        c.create_line(mx, Y(1.0), w - mx, Y(1.0), fill=SEP)
        try:
            thr = float(self.v_gap.get())
        except ValueError:
            thr = 1.5
        c.create_line(mx, Y(thr), w - mx, Y(thr), fill=DIMMER, dash=(3, 3))
        c.create_text(w - mx, Y(thr) - px(8), text=f"{thr:g}×", fill=DIM, font=FONT_LABEL, anchor="e")

        ratio, judge = an["stats"]["ratio"], an["stats"]["judge"]
        cols = int(w - 2 * mx)
        per = n / max(cols, 1)
        for xcol in range(cols):
            a, b = int(xcol * per), int((xcol + 1) * per) + 1
            seg = [ratio[i] for i in range(max(1, a), min(n, b)) if judge[i]]
            if not seg:
                continue
            r = max(seg)
            c.create_line(mx + xcol, Y(0), mx + xcol, Y(r), fill=TRACK if r < thr else FIELD_LINE)

        # Ticked events are lit: amber for missing frames, blue for repeats. Unticked ones are faint.
        half = px(4)
        for idx, e in enumerate(an["events"]):
            x = X(e.frame)
            if e.kind == "missing":
                col = ACCENT if e.apply else theme.mix(ACCENT, PANEL, 0.4)
            elif e.kind == "repeat":
                col = REPEAT if e.apply else theme.mix(REPEAT, PANEL, 0.4)
            else:
                col = DIM
            c.create_line(x, top - px(2), x, bot, fill=col, width=1)
            c.create_polygon(x - half, my, x + half, my, x, my + px(7), fill=col, outline="")
            if idx == self.sel_event:
                c.create_rectangle(x - half - 1, my - px(2), x + half + 1, bot + px(2), outline=TEXT)

    def on_canvas_click(self, ev):
        an = self.an()
        if not an or not an["events"]:
            return
        w, h, mx, my = self.tl_geom()
        n = max(an["n"], 2)
        frame = (ev.x - mx) / max(w - 2 * mx, 1) * (n - 1)
        idx = min(range(len(an["events"])), key=lambda k: abs(an["events"][k].frame - frame))
        self.select_event(idx)

    # thumbnails -----------------------------------------------------
    def set_thumb(self, k, image=None, text=""):
        """Show a frame in thumbnail k, or words on an empty one."""
        image = image or tk.PhotoImage(width=self.thumb_w, height=self.thumb_h)
        self.thumb_labels[k].configure(image=image, text=text)
        self.thumb_labels[k].image = image   # kept here so it is not garbage-collected

    def clear_thumbs(self):
        for k, cap in enumerate(self.thumb_caps):
            self.set_thumb(k, text="Select an event to see the frames around it." if k == 1 else "")
            cap.configure(text="")

    def load_thumbs(self, an, e):
        self.thumb_token += 1
        token = self.thumb_token
        if e.kind == "missing" or e.kind == "long":
            frames = [e.frame - 2, e.frame - 1, e.frame]
            caps = ["before", "last before gap", "first after gap"]
        else:
            frames = [e.frame - 1, e.frame, e.frame + 1]
            caps = ["before", "repeat" if e.kind == "repeat" else "after cut", "after"]
        ff = self.v_ffmpeg.get().strip() or core.find_tool("ffmpeg")
        for k, (cap, n, txt) in enumerate(zip(self.thumb_caps, frames, caps)):
            self.thumb_labels[k].configure(text="")
            cap.configure(text=f"{n} · {txt}" if 0 <= n < an["n"] else "")

        def work():
            for k, n in enumerate(frames):
                if token != self.thumb_token:
                    return
                arr = core.extract_frame(an["path"], n, an["fps"], ff, self.thumb_w) if 0 <= n < an["n"] else None
                self.q.put(("thumb", (token, k, arr)))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ helpers
    def update_custom(self):
        self.e_custom.configure(state="normal" if FPS_CHOICES.get(self.v_fps.get()) == "custom" else "disabled")

    def refresh_models(self):
        models = core.list_models(self.v_rife.get())
        self.cb_model["values"] = models
        if models and self.v_model.get() not in models:
            self.v_model.set("rife-v4.6" if "rife-v4.6" in models else models[-1])

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="Select clips",
            filetypes=[("Video", " ".join("*" + e for e in VIDEO_EXTS)), ("All", "*.*")])
        self.add_paths(paths)

    def drop_files(self, paths):
        """Dropped files and folders: video files are added, folders give the video files directly inside them."""
        found, skipped = [], []
        for p in paths:
            if os.path.isdir(p):
                found += sorted(os.path.join(p, f) for f in os.listdir(p)
                                if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(os.path.join(p, f)))
            elif p.lower().endswith(VIDEO_EXTS):
                found.append(p)
            else:
                skipped.append(os.path.basename(p))
        if skipped:
            self.write_log(f"  Not a video file, left out: {', '.join(skipped)}")
        self.add_paths(p.replace("\\", "/") for p in found)

    def add_paths(self, paths):
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                self.lb.insert("end", p)
        if self.files and not self.current:
            self.lb.selection_set(0)
            self.on_clip_select()

    def remove_files(self):
        for i in reversed(self.lb.curselection()):
            p = self.files[i]
            self.lb.delete(i)
            del self.files[i]
            self.results.pop(p, None)
            if p == self.current:
                self.current = None
        self.show_review()

    def clear_files(self):
        self.lb.delete(0, "end")
        self.files.clear()
        self.results.clear()
        self.current = None
        self.show_review()

    def pick_outdir(self):
        d = filedialog.askdirectory()
        if d:
            self.v_outdir.set(d)
            self.v_outmode.set("folder")

    def pick_rife(self):
        p = filedialog.askopenfilename(title="rife-ncnn-vulkan.exe",
                                       filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.v_rife.set(p)
            self.refresh_models()

    def pick_ffmpeg(self):
        p = filedialog.askopenfilename(title="ffmpeg.exe",
                                       filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.v_ffmpeg.set(p)

    def write_log(self, text):
        """Clip names and other headings are bright, results green, errors red, the rest muted."""
        s = text.strip()
        if "ERROR" in s:
            tag = "err"
        elif s.startswith("done:") or s.startswith("RIFE ready") or s.startswith("ffmpeg ready"):
            tag = "ok"
        elif text and not text.startswith(" "):
            tag = "head"
        else:
            tag = None
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def load_settings(self):
        try:
            with open(settings_path()) as f:
                return json.load(f)
        except Exception:
            return {}

    def save_settings(self):
        s = {"rife": self.v_rife.get(), "ffmpeg": self.v_ffmpeg.get(),
             "model": self.v_model.get(), "outmode": self.v_outmode.get(),
             "outdir": self.v_outdir.get(), "fps2": self.v_fps.get(),
             "fps_custom": self.v_fps_custom.get(), "prores": self.v_prores.get(),
             "gap_ratio": self.v_gap.get(), "min_conf": self.v_minconf.get(),
             "max_insert": self.v_maxins.get(), "repeats": self.v_repeats.get(),
             "periodic": self.v_periodic.get(), "fill_static": self.v_fillstatic.get()}
        try:
            with open(settings_path(), "w") as f:
                json.dump(s, f, indent=2)
        except Exception:
            pass

    def make_options(self):
        mode = FPS_CHOICES[self.v_fps.get()]
        if mode == "custom":
            float(self.v_fps_custom.get())  # validate
            mode = self.v_fps_custom.get()
        period = self.v_period.get().strip()
        return core.Options(
            ffmpeg=self.v_ffmpeg.get().strip(), ffprobe="", rife=self.v_rife.get().strip(),
            model=self.v_model.get().strip() or "rife-v4.6",
            prores=PRORES_CHOICES[self.v_prores.get()], out_fps=mode,
            gap_ratio=float(self.v_gap.get()), min_conf=float(self.v_minconf.get()),
            max_insert=int(self.v_maxins.get()), detect_repeats=self.v_repeats.get(),
            periodic=self.v_periodic.get(), fill_static=self.v_fillstatic.get(),
            period=int(period) if period else None)

    # ------------------------------------------------------------- worker
    def start(self, do_render):
        if not self.files:
            self.ask("No clips", "There are no clips in the list. Add one or more clips first.")
            return
        try:
            opt = self.make_options()
        except ValueError:
            self.ask("Check the numbers", "A field that needs a number holds something else. "
                     "Check the detection settings and the custom frame rate.")
            return
        if self.v_outmode.get() == "folder" and not os.path.isdir(self.v_outdir.get()):
            self.ask("Output folder not found", "The output folder does not exist. "
                     "Choose another one with Browse…, or switch to Next to source.")
            return
        self.save_settings()
        self.cancel_flag.clear()
        self.set_busy(True)
        outdir = self.v_outdir.get() if self.v_outmode.get() == "folder" else None
        args = (list(self.files), opt, do_render, outdir)
        self.worker = threading.Thread(target=self.run_jobs, args=args, daemon=True)
        self.worker.start()

    def run_jobs(self, files, opt, do_render, outdir):
        log = lambda t: self.q.put(("log", t))
        cancel = self.cancel_flag.is_set
        prog = lambda i, t: self.q.put(("progress", (i, t)))
        n = len(files)
        errors, canceled = 0, False
        for k, path in enumerate(files, 1):
            count = f" {k}/{n}" if n > 1 else ""
            try:
                an = self.results.get(path)
                if not do_render or an is None:
                    self.q.put(("step", ("Analyzing" + count, "frames")))
                    if an is not None:
                        core.resolve_tools(opt)
                        events, stats = core.classify(an["m"], opt, an["fps"])
                        an = dict(an, events=events, stats=stats)
                        log(os.path.basename(path))
                        log("  re-classified from saved measurements")
                        log("  " + core.summary(an))
                    else:
                        an = core.analyze(path, opt, log=log, cancel=cancel, progress=prog)
                    self.q.put(("analyzed", (path, an)))
                if do_render:
                    self.q.put(("step", ("Rendering" + count, "frames")))
                    out = core.default_output(path, core.out_fps_for(an, opt), outdir)
                    core.render(an, out, opt, log=log, progress=prog, cancel=cancel)
                    log(f"  done: {out}")
            except core.Cancelled:
                log("  canceled")
                canceled = True
                break
            except Exception as e:
                log(f"  ERROR: {e}")
                errors += 1
            log("")
        self.q.put(("done", ("Render" if do_render else "Analysis", errors, canceled)))

    def offer_download(self, which, startup=False):
        if self.worker and self.worker.is_alive():
            return
        dest = download_dir()
        facts = {"rife": "RIFE: rife-ncnn-vulkan with all models, a few hundred MB",
                 "ffmpeg": "ffmpeg and ffprobe: Gyan's release essentials build, about 110 MB"}
        tools = " and ".join("RIFE" if w == "rife" else "ffmpeg" for w in which)
        text = f"Download {tools} now?"
        if startup:
            one = len(which) == 1
            text = (f"{tools} {'was' if one else 'were'} not found on this computer. "
                    f"Download {'it' if one else 'them'} now?")
        details = "\n".join([facts[w] for w in which] + [f"Saved to {dest}"])
        if self.ask(f"Download {tools}", text, ("Download", "Not now"), details) != "Download":
            return
        self.cancel_flag.clear()
        self.set_busy(True)
        self.worker = threading.Thread(target=self.run_download, args=(dest, list(which)), daemon=True)
        self.worker.start()

    def run_download(self, dest, which):
        log = lambda t: self.q.put(("log", t))
        prog = lambda i, t: self.q.put(("progress", (i, t)))
        errors, canceled = 0, False
        for w in which:
            self.q.put(("step", ("Downloading " + ("RIFE" if w == "rife" else "ffmpeg"), "MB")))
            try:
                if w == "rife":
                    self.q.put(("rife", download_rife(dest, log, prog, self.cancel_flag.is_set)))
                else:
                    self.q.put(("ffmpeg", download_ffmpeg(dest, log, prog, self.cancel_flag.is_set)))
            except core.Cancelled:
                log("  download canceled")
                canceled = True
                break
            except Exception as e:
                log(f"  ERROR: download failed: {e}")
                errors += 1
                if w == "rife":
                    log("  Manual download: github.com/nihui/rife-ncnn-vulkan/releases, "
                        "then choose the exe with Browse…")
                else:
                    log("  Manual install: winget install Gyan.FFmpeg, or gyan.dev/ffmpeg/builds")
            log("")
        self.q.put(("done", ("Download", errors, canceled)))

    def cancel(self):
        self.cancel_flag.set()
        self.set_token("Canceling")

    def set_token(self, text):
        """The status in the header: muted at rest, lit while a job runs."""
        self.token.configure(text=text, style="Token.TLabel" if text == "Ready" else "Busy.Token.TLabel")

    def set_busy(self, busy):
        st = "disabled" if busy else "normal"
        for b in (self.b_an, self.b_go, self.b_dl, self.b_dlff, self.b_all, self.b_none, self.b_auto):
            b.configure(state=st)
        self.b_cancel.configure(state="normal" if busy else "disabled")
        if busy:
            self.job_start = time.monotonic()
            self.set_token("Starting")
            self.show_progress(0, 0)

    def show_progress(self, done, total):
        """The bar, and under it how far the step is, the time left and the percentage.

        A total of 0 means the total is not known: then only the count is shown.
        """
        self.bar.set(done, total)
        amount = (lambda n: f"{n / 1e6:,.0f}") if self.unit == "MB" else (lambda n: f"{n:,}")
        if not total:
            self.v_progress.set(f"{amount(done)} {self.unit}" if done else "Starting…")
            self.v_percent.set("")
            return
        text = f"{amount(done)} of {amount(total)} {self.unit}"
        spent = time.monotonic() - self.step_start
        if 0 < done < total and spent >= 2:
            text += f" · {clock(spent * (total - done) / done)} left"
        self.v_progress.set(text)
        self.v_percent.set(f"{min(100 * done // total, 100)}%")

    def finish(self, what, errors, canceled):
        self.set_busy(False)
        self.set_token("Ready")
        self.bar.set(0, 1)
        self.v_percent.set("")
        if canceled:
            self.v_progress.set(f"{what} canceled")
        elif errors:
            self.v_progress.set(f"{what} finished with {errors} error{'' if errors == 1 else 's'} · see the log")
        else:
            self.v_progress.set(f"{what} finished · {clock(time.monotonic() - self.job_start)}")

    def poll(self):
        progress = None   # only the newest reading is shown
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.write_log(val)
                elif kind == "step":
                    token, self.unit = val
                    self.set_token(token)
                    self.step_start = time.monotonic()
                    self.show_progress(0, 0)
                    progress = None
                elif kind == "progress":
                    progress = val
                elif kind == "analyzed":
                    path, an = val
                    self.results[path] = an
                    if self.current is None:
                        self.current = path
                        if path in self.files:
                            self.lb.selection_clear(0, "end")
                            self.lb.selection_set(self.files.index(path))
                    if path == self.current:
                        self.show_review()
                elif kind == "thumb":
                    token, k, arr = val
                    if token == self.thumb_token and arr is not None:
                        self.set_thumb(k, png_photo(arr))
                elif kind == "rife":
                    self.v_rife.set(val)
                    self.refresh_models()
                    self.save_settings()
                elif kind == "ffmpeg":
                    self.v_ffmpeg.set(val)
                    self.save_settings()
                elif kind == "done":
                    self.finish(*val)
                    progress = None
        except queue.Empty:
            pass
        if progress:
            self.show_progress(*progress)
        self.root.after(80, self.poll)

    def on_close(self):
        if self.worker and self.worker.is_alive():
            answer = self.ask("Job running", "A job is still running. Quitting cancels it, "
                              "and a half-written output file is deleted.",
                              ("Keep working", "Cancel and quit"))
            if answer != "Cancel and quit":
                return
            self.cancel_flag.set()
        self.save_settings()
        self.root.destroy()


def main():
    set_dpi_awareness()
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
