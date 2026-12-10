#!/usr/bin/env python3
"""Carousel Splitter (Windows): cut wide images into equal slides (default 1080x1350).

SPDX-License-Identifier: GPL-3.0-or-later

Requires: Python 3.9+, Pillow, tkinterdnd2 (optional, enables drag & drop).
Run:      python carousel_splitter_win.py [image ...]
"""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except ImportError:  # app still works, just without drag & drop
    BaseTk = tk.Tk
    HAS_DND = False

# Very long carousel images can exceed Pillow's default "decompression bomb" limit.
Image.MAX_IMAGE_PIXELS = None

FORMATS = [("PNG", "PNG", "png"), ("JPEG", "JPEG", "jpg")]
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}

LIGHT = {
    "bg": "#f3f3f3", "fg": "#1a1a1a", "muted": "#6b6b6b", "field": "#ffffff",
    "button": "#e1e1e1", "button_active": "#d0d0d0", "border": "#c4c4c4",
    "select": "#0078d4", "select_fg": "#ffffff", "canvas": "#e4e4e4",
    "placeholder": "#666666",
}
DARK = {
    "bg": "#202020", "fg": "#f0f0f0", "muted": "#9a9a9a", "field": "#2d2d2d",
    "button": "#333333", "button_active": "#444444", "border": "#4a4a4a",
    "select": "#0a64ad", "select_fg": "#ffffff", "canvas": "#161616",
    "placeholder": "#8a8a8a",
}


def system_prefers_dark():
    """True if Windows apps use the dark theme (Settings > Personalization > Colors).

    Set CAROUSEL_SPLITTER_THEME=dark|light to force a theme (useful for testing).
    """
    forced = os.environ.get("CAROUSEL_SPLITTER_THEME", "").lower()
    if forced in ("dark", "light"):
        return forced == "dark"
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def load_oriented(path):
    """Open an image, honouring EXIF orientation."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    img.load()
    return img


class SplitterApp(BaseTk):
    def __init__(self, paths=()):
        super().__init__()
        self.title("Carousel Splitter")
        self.geometry("1020x660")
        self.minsize(820, 520)

        self.items = []          # [{"path": str, "size": (w, h)}]
        self.current = None      # index of the previewed item
        self.current_img = None  # PIL image of the previewed item
        self.photo = None        # cached ImageTk for the canvas
        self.photo_key = None
        self.output_root = None  # None -> next to each image
        self.last_out_dir = None

        self.w_var = tk.StringVar(value="1080")
        self.h_var = tk.StringVar(value="1350")
        self.prefix_var = tk.StringVar(value="slide")
        self.format_var = tk.StringVar(value=FORMATS[0][0])
        for v in (self.w_var, self.h_var):
            v.trace_add("write", lambda *_: self._on_settings_changed())

        self.dark = None
        self.pal = LIGHT
        self.style = ttk.Style(self)
        self._build_ui()
        self._apply_theme(system_prefers_dark())
        self.after(2000, self._poll_theme)

        if HAS_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)

        self._render()
        self.after(50, lambda: self.add_files(paths))

    # ---------- UI ----------
    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(self, bg=self.pal["canvas"], highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda e: self._render())

        side = ttk.Frame(self, padding=12)
        side.grid(row=0, column=1, sticky="ns")

        btns = ttk.Frame(side)
        btns.pack(fill="x")
        ttk.Button(btns, text="Open Images…", command=self.on_open).pack(side="left")
        ttk.Button(btns, text="Remove", command=self.on_remove).pack(side="left", padx=6)
        ttk.Button(btns, text="Clear", command=self.on_clear).pack(side="left")

        list_frame = ttk.Frame(side)
        list_frame.pack(fill="both", expand=True, pady=(8, 8))
        self.listbox = tk.Listbox(list_frame, height=6, width=38, exportselection=False)
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        form = ttk.LabelFrame(side, text="Slides", padding=8)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Slide width (px)").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Spinbox(form, from_=1, to=20000, textvariable=self.w_var, width=10).grid(
            row=0, column=1, sticky="e")
        ttk.Label(form, text="Slide height (px)").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Spinbox(form, from_=1, to=20000, textvariable=self.h_var, width=10).grid(
            row=1, column=1, sticky="e")
        ttk.Label(form, text="File name prefix").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(form, textvariable=self.prefix_var, width=12).grid(row=2, column=1, sticky="e")
        ttk.Label(form, text="Format").grid(row=3, column=0, sticky="w", pady=3)
        self.format_combo = ttk.Combobox(form, textvariable=self.format_var, state="readonly",
                                         width=9, values=[f[0] for f in FORMATS])
        self.format_combo.grid(row=3, column=1, sticky="e")

        ttk.Label(form, text="Output folder").grid(row=4, column=0, sticky="w", pady=(8, 0))
        ttk.Button(form, text="Choose…", command=self.on_choose_folder).grid(
            row=4, column=1, sticky="e", pady=(8, 0))
        self.folder_label = ttk.Label(form, text="Next to each image", style="Dim.TLabel",
                                      wraplength=260, justify="left")
        self.folder_label.grid(row=5, column=0, columnspan=2, sticky="w")

        self.info_label = ttk.Label(side, text="", wraplength=300, justify="left",
                                    style="Dim.TLabel")
        self.info_label.pack(fill="x", pady=8)

        self.split_btn = ttk.Button(side, text="Split Image(s)", command=self.on_split,
                                    state="disabled")
        self.split_btn.pack(fill="x", ipady=4)

    # ---------- Theme ----------
    def _poll_theme(self):
        """Follow the system light/dark setting while the app is running."""
        dark = system_prefers_dark()
        if dark != self.dark:
            self._apply_theme(dark)
        self.after(2000, self._poll_theme)

    def _apply_theme(self, dark):
        self.dark = dark
        p = DARK if dark else LIGHT
        self.pal = p
        st = self.style
        st.theme_use("clam")

        self.configure(bg=p["bg"])
        st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                     bordercolor=p["border"], lightcolor=p["bg"], darkcolor=p["bg"],
                     troughcolor=p["field"], insertcolor=p["fg"], focuscolor=p["bg"])
        st.configure("Dim.TLabel", foreground=p["muted"])
        st.configure("TLabelframe", background=p["bg"], bordercolor=p["border"],
                     lightcolor=p["bg"], darkcolor=p["bg"])
        st.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])

        st.configure("TButton", background=p["button"], foreground=p["fg"],
                     bordercolor=p["border"], lightcolor=p["button"], darkcolor=p["button"],
                     focuscolor=p["button"], padding=(8, 3))
        st.map("TButton",
               background=[("disabled", p["bg"]), ("pressed", p["button_active"]),
                           ("active", p["button_active"])],
               foreground=[("disabled", p["muted"])])

        for name in ("TEntry", "TSpinbox", "TCombobox"):
            st.configure(name, fieldbackground=p["field"], foreground=p["fg"],
                         insertcolor=p["fg"], bordercolor=p["border"],
                         lightcolor=p["field"], darkcolor=p["field"],
                         selectbackground=p["select"], selectforeground=p["select_fg"])
        for name in ("TSpinbox", "TCombobox"):
            st.configure(name, background=p["button"], arrowcolor=p["fg"])
        st.map("TCombobox",
               fieldbackground=[("readonly", p["field"])],
               foreground=[("readonly", p["fg"]), ("disabled", p["muted"])],
               selectbackground=[("readonly", p["field"])],
               selectforeground=[("readonly", p["fg"])],
               background=[("active", p["button_active"])])
        st.configure("Vertical.TScrollbar", background=p["button"], troughcolor=p["field"],
                     bordercolor=p["border"], lightcolor=p["button"], darkcolor=p["button"],
                     arrowcolor=p["fg"])
        st.map("Vertical.TScrollbar", background=[("active", p["button_active"])])

        # Classic tk widgets and the combobox drop-down list don't follow ttk styles.
        self.listbox.configure(bg=p["field"], fg=p["fg"], selectbackground=p["select"],
                               selectforeground=p["select_fg"], relief="flat", borderwidth=0,
                               highlightthickness=1, highlightbackground=p["border"],
                               highlightcolor=p["select"])
        self.canvas.configure(bg=p["canvas"])
        self.option_add("*TCombobox*Listbox.background", p["field"])
        self.option_add("*TCombobox*Listbox.foreground", p["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", p["select"])
        self.option_add("*TCombobox*Listbox.selectForeground", p["select_fg"])
        try:  # drop-down already created: restyle it directly
            pop = self.tk.call("ttk::combobox::PopdownWindow", str(self.format_combo))
            self.tk.call(f"{pop}.f.l", "configure", "-background", p["field"],
                         "-foreground", p["fg"], "-selectbackground", p["select"],
                         "-selectforeground", p["select_fg"])
        except tk.TclError:
            pass

        self._set_titlebar_dark(dark)
        self._render()

    def _set_titlebar_dark(self, dark):
        """Dark title bar on Windows 10 (20H1+) and 11. Best effort."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            value = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 on older builds)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
            # make Windows repaint the frame right away
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)
        except Exception:  # noqa: BLE001
            pass

    # ---------- Helpers ----------
    def _tile_size(self):
        try:
            return max(0, int(self.w_var.get())), max(0, int(self.h_var.get()))
        except ValueError:
            return 0, 0

    @staticmethod
    def _grid_for(size, tile):
        tw, th = tile
        iw, ih = size
        if tw <= 0 or th <= 0:
            return 0, 0, iw, ih
        return iw // tw, ih // th, iw % tw, ih % th

    def _total_slides(self):
        tile = self._tile_size()
        total = 0
        for it in self.items:
            cols, rows, _, _ = self._grid_for(it["size"], tile)
            total += cols * rows
        return total

    def _out_dir_for(self, item, used):
        base = os.path.splitext(os.path.basename(item["path"]))[0]
        root = self.output_root or os.path.dirname(item["path"])
        out = os.path.join(root, f"{base}_slides")
        n, candidate = 2, out
        while candidate in used:
            candidate = f"{out}_{n}"
            n += 1
        used.add(candidate)
        return candidate

    # ---------- Files ----------
    def on_open(self, *_):
        types = [("Images", "*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp"), ("All files", "*.*")]
        paths = filedialog.askopenfilenames(title="Open images", filetypes=types)
        self.add_files(paths)

    def _on_drop(self, event):
        self.add_files(self.tk.splitlist(event.data))

    def add_files(self, paths):
        known = {it["path"] for it in self.items}
        first_new = None
        errors = []
        for p in paths:
            p = os.path.abspath(p)
            if os.path.splitext(p)[1].lower() not in EXTENSIONS or p in known:
                continue
            try:
                with Image.open(p) as im:
                    size = ImageOps.exif_transpose(im).size
            except Exception as e:  # noqa: BLE001
                errors.append(f"{os.path.basename(p)}: {e}")
                continue
            self.items.append({"path": p, "size": size})
            known.add(p)
            if first_new is None:
                first_new = len(self.items) - 1
        self._refresh_list()
        if first_new is not None:
            self._select(first_new)
        if errors:
            messagebox.showwarning("Could not open some files", "\n".join(errors))

    def on_remove(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        del self.items[sel[0]]
        self.current = None
        self.current_img = None
        self._refresh_list()
        if self.items:
            self._select(min(sel[0], len(self.items) - 1))
        else:
            self._render()

    def on_clear(self):
        self.items.clear()
        self.current = None
        self.current_img = None
        self._refresh_list()
        self._render()

    def _refresh_list(self):
        self.listbox.delete(0, "end")
        for it in self.items:
            w, h = it["size"]
            self.listbox.insert("end", f"{os.path.basename(it['path'])}  ({w}×{h})")
        self._update_info()

    def _select(self, index):
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self.listbox.see(index)
        self._show(index)

    def _on_select(self, *_):
        sel = self.listbox.curselection()
        if sel:
            self._show(sel[0])

    def _show(self, index):
        if index == self.current and self.current_img is not None:
            return
        try:
            self.current_img = load_oriented(self.items[index]["path"])
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Could not open image", str(e))
            return
        self.current = index
        self.photo_key = None
        self._update_info()
        self._render()

    def on_choose_folder(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self.output_root = d
            self.folder_label.config(text=d)

    # ---------- Info + drawing ----------
    def _on_settings_changed(self):
        self._update_info()
        self._render()

    def _update_info(self):
        if not self.items:
            self.info_label.config(text="")
            self.split_btn.config(state="disabled")
            return
        tile = self._tile_size()
        lines = []
        if self.current is not None and self.current < len(self.items):
            size = self.items[self.current]["size"]
            cols, rows, lx, ly = self._grid_for(size, tile)
            lines.append(f"Image: {size[0]} × {size[1]} px")
            lines.append(f"Result: {cols} × {rows} = {cols * rows} slide(s)")
            if lx or ly:
                lines.append(f"⚠ Leftover of {lx} px (width) / {ly} px (height) will be ignored.")
        if len(self.items) > 1:
            lines.append(f"Total: {self._total_slides()} slide(s) from {len(self.items)} images")
        self.info_label.config(text="\n".join(lines))
        self.split_btn.config(state="normal" if self._total_slides() > 0 else "disabled")

    def _render(self):
        c = self.canvas
        c.delete("all")
        cw, ch = c.winfo_width(), c.winfo_height()
        if cw < 2 or ch < 2:
            return
        if self.current_img is None:
            hint = "Drag images here\nor click “Open Images…”" if HAS_DND \
                else "Click “Open Images…”"
            c.create_text(cw / 2, ch / 2, text=hint, fill=self.pal["placeholder"],
                          font=("Segoe UI", 14), justify="center")
            return

        iw, ih = self.current_img.size
        scale = min(cw / iw, ch / ih)
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))
        key = (self.current, dw, dh)
        if key != self.photo_key:
            preview = self.current_img.convert("RGBA").resize((dw, dh), Image.LANCZOS)
            self.photo = ImageTk.PhotoImage(preview)
            self.photo_key = key
        ox, oy = (cw - dw) / 2, (ch - dh) / 2
        c.create_image(ox, oy, image=self.photo, anchor="nw")

        tw, th = self._tile_size()
        cols, rows, _, _ = self._grid_for((iw, ih), (tw, th))
        for i in range(1, cols + 1):
            x = ox + i * tw * scale
            c.create_line(x, oy, x, oy + dh, fill="#ff4040", width=2, dash=(8, 5))
        for j in range(1, rows + 1):
            y = oy + j * th * scale
            c.create_line(ox, y, ox + dw, y, fill="#ff4040", width=2, dash=(8, 5))

    # ---------- Split ----------
    def on_split(self):
        tile = self._tile_size()
        tw, th = tile
        if not self.items or tw <= 0 or th <= 0:
            return
        fmt_name, fmt, ext = next(f for f in FORMATS if f[0] == self.format_var.get())
        prefix = self.prefix_var.get().strip() or "slide"

        used, saved, skipped, errors = set(), 0, 0, []
        self.split_btn.config(state="disabled")
        for it in self.items:
            cols, rows, _, _ = self._grid_for(it["size"], tile)
            if cols * rows == 0:
                skipped += 1
                continue
            try:
                img = load_oriented(it["path"])
                if fmt == "JPEG" and img.mode != "RGB":
                    img = img.convert("RGB")
                out_dir = self._out_dir_for(it, used)
                os.makedirs(out_dir, exist_ok=True)
                digits = max(2, len(str(cols * rows)))
                n = 0
                for r in range(rows):
                    for c in range(cols):
                        n += 1
                        tile_img = img.crop((c * tw, r * th, (c + 1) * tw, (r + 1) * th))
                        out = os.path.join(out_dir, f"{prefix}_{n:0{digits}d}.{ext}")
                        if fmt == "JPEG":
                            tile_img.save(out, "JPEG", quality=95)
                        else:
                            tile_img.save(out, "PNG")
                saved += n
                self.last_out_dir = out_dir
                self.update_idletasks()
            except Exception as e:  # noqa: BLE001
                errors.append(f"{os.path.basename(it['path'])}: {e}")
        self._update_info()

        msg = f"Saved {saved} slide(s)."
        if skipped:
            msg += f"\n{skipped} image(s) skipped (smaller than one slide)."
        if errors:
            messagebox.showerror("Errors", msg + "\n\n" + "\n".join(errors))
            return
        if saved and messagebox.askyesno("Done", msg + "\n\nOpen the output folder?"):
            self._open_folder(self.last_out_dir)
        elif not saved:
            messagebox.showinfo("Nothing to do", msg)

    @staticmethod
    def _open_folder(path):
        if not path:
            return
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])


def main():
    if sys.platform.startswith("win"):
        try:  # crisp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    SplitterApp(sys.argv[1:]).mainloop()


if __name__ == "__main__":
    main()
