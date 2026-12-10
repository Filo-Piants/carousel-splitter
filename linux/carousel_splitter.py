#!/usr/bin/env python3
"""Carousel Splitter: cut a wide image into equal slides (default 1080x1350).

SPDX-License-Identifier: GPL-3.0-or-later

Requires: python3, PyGObject, GTK 4.10+, libadwaita 1.4+, gdk-pixbuf.
Run:      python3 carousel_splitter.py
"""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")

from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

FORMATS = [("PNG", "png", "png"), ("JPEG", "jpeg", "jpg")]


class SplitterWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("Carousel Splitter")
        self.set_default_size(980, 640)

        self.pixbuf = None
        self.image_path = None
        self.output_dir = None

        # ---------- Preview ----------
        self.preview = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.preview.set_draw_func(self._draw_preview)
        self.preview.set_size_request(400, 300)

        self.empty = Adw.StatusPage(
            icon_name="image-x-generic-symbolic",
            title="No image loaded",
            description="Open the long image you want to split into slides, or drop it here.",
            hexpand=True,
            vexpand=True,
        )
        open_btn = Gtk.Button(label="Open Image…", halign=Gtk.Align.CENTER)
        open_btn.add_css_class("suggested-action")
        open_btn.add_css_class("pill")
        open_btn.connect("clicked", self.on_open)
        self.empty.set_child(open_btn)

        self.stack = Gtk.Stack()
        self.stack.add_named(self.empty, "empty")
        self.stack.add_named(self.preview, "preview")

        # ---------- Settings ----------
        self.width_row = Adw.SpinRow.new_with_range(1, 20000, 1)
        self.width_row.set_title("Slide width (px)")
        self.width_row.set_value(1080)
        self.width_row.connect("notify::value", self._on_settings_changed)

        self.height_row = Adw.SpinRow.new_with_range(1, 20000, 1)
        self.height_row.set_title("Slide height (px)")
        self.height_row.set_value(1350)
        self.height_row.connect("notify::value", self._on_settings_changed)

        self.prefix_row = Adw.EntryRow(title="File name prefix")
        self.prefix_row.set_text("slide")

        self.format_row = Adw.ComboRow(title="Format")
        self.format_row.set_model(Gtk.StringList.new([f[0] for f in FORMATS]))

        self.folder_row = Adw.ActionRow(title="Output folder", subtitle="Next to the image")
        folder_btn = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
        folder_btn.connect("clicked", self.on_choose_folder)
        self.folder_row.add_suffix(folder_btn)

        group = Adw.PreferencesGroup(title="Slides")
        for row in (self.width_row, self.height_row, self.prefix_row,
                    self.format_row, self.folder_row):
            group.add(row)

        self.info_label = Gtk.Label(label="", wrap=True, xalign=0)
        self.info_label.add_css_class("dim-label")

        self.split_btn = Gtk.Button(label="Split Image")
        self.split_btn.add_css_class("suggested-action")
        self.split_btn.add_css_class("pill")
        self.split_btn.set_sensitive(False)
        self.split_btn.connect("clicked", self.on_split)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        side.set_margin_top(12)
        side.set_margin_bottom(12)
        side.set_margin_start(12)
        side.set_margin_end(12)
        side.set_size_request(320, -1)
        side.append(group)
        side.append(self.info_label)
        side.append(self.split_btn)

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        content.append(self.stack)
        content.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        content.append(side)

        # ---------- Header + layout ----------
        header = Adw.HeaderBar()
        open_header = Gtk.Button(icon_name="document-open-symbolic",
                                 tooltip_text="Open image")
        open_header.connect("clicked", self.on_open)
        header.pack_start(open_header)

        self.toasts = Adw.ToastOverlay()
        self.toasts.set_child(content)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(self.toasts)
        self.set_content(view)

        # ---------- Drag & drop ----------
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

    # ---------- Helpers ----------
    def _fmt(self):
        return FORMATS[self.format_row.get_selected()]

    def _tile_size(self):
        return int(self.width_row.get_value()), int(self.height_row.get_value())

    def _grid(self):
        """Return (cols, rows, leftover_x, leftover_y) for the loaded image."""
        if not self.pixbuf:
            return 0, 0, 0, 0
        tw, th = self._tile_size()
        iw, ih = self.pixbuf.get_width(), self.pixbuf.get_height()
        return iw // tw, ih // th, iw % tw, ih % th

    def _on_settings_changed(self, *_):
        self._update_info()
        self.preview.queue_draw()

    def _update_info(self):
        if not self.pixbuf:
            self.info_label.set_text("")
            self.split_btn.set_sensitive(False)
            return
        cols, rows, lx, ly = self._grid()
        iw, ih = self.pixbuf.get_width(), self.pixbuf.get_height()
        text = f"Image: {iw} × {ih} px\nResult: {cols} × {rows} = {cols * rows} slide(s)"
        if lx or ly:
            text += (f"\n⚠ Leftover of {lx} px (width) / {ly} px (height) "
                     "will be ignored.")
        self.info_label.set_text(text)
        self.split_btn.set_sensitive(cols * rows > 0)

    # ---------- Drawing ----------
    def _draw_preview(self, area, cr, width, height):
        if not self.pixbuf:
            return
        iw, ih = self.pixbuf.get_width(), self.pixbuf.get_height()
        scale = min(width / iw, height / ih)
        ox = (width - iw * scale) / 2
        oy = (height - ih * scale) / 2

        cr.save()
        cr.translate(ox, oy)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
        cr.paint()
        cr.restore()

        # Cut lines
        tw, th = self._tile_size()
        cols, rows, _, _ = self._grid()
        cr.set_source_rgba(1.0, 0.25, 0.25, 0.9)
        cr.set_line_width(2)
        cr.set_dash([8, 5])
        for c in range(1, cols + 1):
            x = ox + c * tw * scale
            cr.move_to(x, oy)
            cr.line_to(x, oy + ih * scale)
        for r in range(1, rows + 1):
            y = oy + r * th * scale
            cr.move_to(ox, y)
            cr.line_to(ox + iw * scale, y)
        cr.stroke()

    # ---------- Actions ----------
    def on_open(self, *_):
        dialog = Gtk.FileDialog(title="Open image")
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        flt.add_mime_type("image/png")
        flt.add_mime_type("image/jpeg")
        flt.add_mime_type("image/webp")
        flt.add_mime_type("image/tiff")
        flt.add_mime_type("image/bmp")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dialog.set_filters(filters)
        dialog.open(self, None, self._on_open_done)

    def _on_open_done(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
        except GLib.Error:
            return  # cancelled
        self.load_image(gfile.get_path())

    def _on_drop(self, target, value, x, y):
        files = value.get_files()
        paths = [f.get_path() for f in files if f.get_path()]
        if not paths:
            return False
        if len(paths) > 1:
            self.toasts.add_toast(Adw.Toast.new("Only the first image was loaded"))
        self.load_image(paths[0])
        return True

    def load_image(self, path):
        try:
            self.pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error as e:
            self.toasts.add_toast(Adw.Toast.new(f"Could not open image: {e.message}"))
            return
        self.image_path = path
        base = os.path.splitext(os.path.basename(path))[0]
        self.output_dir = os.path.join(os.path.dirname(path), f"{base}_slides")
        self.folder_row.set_subtitle(self.output_dir)
        self.set_title(os.path.basename(path))

        self.stack.set_visible_child_name("preview")
        self._update_info()
        self.preview.queue_draw()

    def on_choose_folder(self, *_):
        dialog = Gtk.FileDialog(title="Choose output folder")
        dialog.select_folder(self, None, self._on_folder_done)

    def _on_folder_done(self, dialog, result):
        try:
            gfile = dialog.select_folder_finish(result)
        except GLib.Error:
            return
        self.output_dir = gfile.get_path()
        self.folder_row.set_subtitle(self.output_dir)

    def on_split(self, *_):
        if not self.pixbuf or not self.output_dir:
            return
        tw, th = self._tile_size()
        cols, rows, _, _ = self._grid()
        _, fmt, ext = self._fmt()
        prefix = self.prefix_row.get_text().strip() or "slide"
        digits = max(2, len(str(cols * rows)))

        try:
            os.makedirs(self.output_dir, exist_ok=True)
            n = 0
            for r in range(rows):
                for c in range(cols):
                    n += 1
                    tile = self.pixbuf.new_subpixbuf(c * tw, r * th, tw, th)
                    out = os.path.join(self.output_dir, f"{prefix}_{n:0{digits}d}.{ext}")
                    opts = (["quality"], ["95"]) if fmt == "jpeg" else ([], [])
                    tile.savev(out, fmt, *opts)
        except (GLib.Error, OSError) as e:
            msg = getattr(e, "message", str(e))
            self.toasts.add_toast(Adw.Toast.new(f"Error: {msg}"))
            return

        toast = Adw.Toast.new(f"Saved {n} slide(s)")
        toast.set_button_label("Open Folder")
        toast.connect("button-clicked", self._open_folder)
        self.toasts.add_toast(toast)

    def _open_folder(self, *_):
        Gtk.show_uri(self, GLib.filename_to_uri(self.output_dir, None), Gdk.CURRENT_TIME)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.Filo_Piants.CarouselSplitter",
                         flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_activate(self):
        win = self.props.active_window or SplitterWindow(application=self)
        win.present()

    def do_open(self, files, n_files, hint):
        win = self.props.active_window or SplitterWindow(application=self)
        win.present()
        if n_files:
            win.load_image(files[0].get_path())


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
