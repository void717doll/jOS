"""shared search, navigation and selection for dusk menus."""
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk
import dwm_theme


class Menu:
    def __init__(self, title, lines, matches, choose, *, icons=False, close=False, monitor=None):
        self.matches = matches
        self.choose = choose
        self.lines = lines
        self.close = close
        self.status = 1
        self.favorite_bg = dwm_theme.apply()
        self.window = Gtk.Window(title=title)
        self.window.set_skip_taskbar_hint(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.window.add(box)
        header = Gtk.Box()
        box.pack_start(header, False, False, 0)
        if title and not icons:
            prompt = Gtk.Label(label=title.rstrip(':'), xpad=9, ellipsize=3, max_width_chars=28)
            prompt.get_style_context().add_class('heading')
            header.add(prompt)
        self.search = Gtk.Entry(hexpand=True)
        header.add(self.search)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        # the built-in scrollbar forces a three-row minimum.
        policy = Gtk.PolicyType.EXTERNAL if lines < 4 else Gtk.PolicyType.AUTOMATIC
        scroll.set_policy(Gtk.PolicyType.NEVER, policy)
        box.add(scroll)
        self.results = Gtk.TreeView(headers_visible=False, enable_search=False,
                                    activate_on_single_click=True, can_focus=False,
                                    fixed_height_mode=True)
        column = Gtk.TreeViewColumn()
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        if icons:
            icon = Gtk.CellRendererPixbuf(stock_size=Gtk.IconSize.MENU, width=30, ypad=0)
            column.pack_start(icon, False)
            column.add_attribute(icon, 'gicon', 3)
            column.add_attribute(icon, 'cell-background', 1)
        label = Gtk.CellRendererText(ellipsize=3, ypad=1, xpad=2 if icons else 9)
        column.pack_start(label, True)
        column.add_attribute(label, 'text', 0)
        column.add_attribute(label, 'cell-background', 1)
        if close:
            column.pack_end(Gtk.CellRendererText(text='×', width=24, xalign=0.5), False)
        self.results.append_column(column)
        scroll.add(self.results)
        box.show_all()
        row_height = label.get_preferred_height(self.results)[1] + self.results.style_get_property('vertical-separator')
        width = 600
        height = header.get_preferred_height()[1] + lines * row_height
        display = self.window.get_display()
        if monitor is not None and 0 <= monitor < display.get_n_monitors():
            area = display.get_monitor(monitor).get_geometry()
            self.window.move(area.x + (area.width - width) // 2, area.y + (area.height - height) // 2)
        else:
            self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.set_default_size(width, height)
        self.message = Gtk.Label(no_show_all=True, ellipsize=3)
        box.pack_end(self.message, False, False, 0)
        self.results.connect('motion-notify-event', self.hover)
        self.results.connect('button-press-event', self.click)
        self.results.connect('row-activated', self.activate)
        self.search.connect('changed', self.update)
        self.search.connect('activate', self.activate)
        self.window.connect('key-press-event', self.keypress)
        self.window.connect('focus-out-event', lambda widget, event: widget.destroy())
        self.window.connect('destroy', lambda widget: Gtk.main_quit())

    def run(self):
        self.update(self.search)
        self.window.show_all()
        self.search.grab_focus()
        Gtk.main()
        return self.status

    def update(self, entry):
        model = Gtk.ListStore(str, str, object, Gio.Icon)
        for label, value, image, favorite in self.matches(entry.get_text().strip()):
            model.append([label, self.favorite_bg if favorite else None, value, image])
        self.results.set_model(model)
        if len(model):
            self.results.set_cursor(0)
        self.message.hide()

    def activate(self, *args, close=False):
        model, row = self.results.get_selection().get_selected()
        value = model[row][2] if row is not None else None
        try:
            if not self.choose(value, self.search.get_text().strip()):
                return
        except (GLib.Error, OSError) as error:
            self.message.set_text(str(error))
            self.message.show()
            return
        self.status = 2 if close else 0
        self.window.destroy()

    def keypress(self, widget, event):
        key = event.keyval
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            if self.close and key == Gdk.KEY_q:
                self.activate(close=True)
                return True
            key = {Gdk.KEY_n: Gdk.KEY_Down, Gdk.KEY_p: Gdk.KEY_Up,
                   Gdk.KEY_g: Gdk.KEY_Escape}.get(key, key)
        if key in (Gdk.KEY_Escape, Gdk.KEY_Super_L, Gdk.KEY_Super_R):
            self.window.destroy()
            return True
        steps = {Gdk.KEY_Up: -1, Gdk.KEY_Down: 1, Gdk.KEY_Page_Up: -self.lines,
                 Gdk.KEY_Page_Down: self.lines}
        if key not in steps and key != Gdk.KEY_Tab:
            return False
        path, _ = self.results.get_cursor()
        if path is not None:
            model = self.results.get_model()
            if key == Gdk.KEY_Tab:
                self.search.set_text(model[path][0])
                self.search.set_position(-1)
            else:
                index = path.get_indices()[0] + steps[key]
                self.results.set_cursor(max(0, min(index, len(model) - 1)))
        return True

    def hover(self, view, event):
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        if hit and hit[0] != view.get_cursor()[0]:
            view.set_cursor(hit[0])

    def click(self, view, event):
        if event.button == 3:
            self.window.destroy()
            return True
        if self.close and (event.button == 2 or event.x >= view.get_allocated_width() - 24):
            hit = view.get_path_at_pos(int(event.x), int(event.y))
            if hit:
                view.set_cursor(hit[0])
                self.activate(close=True)
            return True
        return False
