import os

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk


def apply():
    palette = os.environ.get('DWM_PALETTE', '#bbbbbb #222222 #444444 #eeeeee #666666')
    fg, bg, border, selected_fg, selected_bg = palette.split()
    style = Gtk.CssProvider()
    style.load_from_data(f"""
        * {{
            font: 14pt monospace;
            color: {fg};
            background-color: {bg};
            background-image: none;
            border-radius: 0;
            border-color: {border};
            box-shadow: none;
            text-shadow: none;
            -gtk-icon-shadow: none;
            outline-color: {fg};
            transition: none;
        }}
        entry {{
            padding: 0 9px;
            min-height: 29px;
            border: 0;
            border-bottom: 1px solid {border};
            caret-color: {fg};
        }}
        expander title {{ padding: 1px 5px; }}
        expander arrow {{ margin-right: 6px; }}
        #group > title, .heading {{ background-color: mix({bg}, {fg}, 0.11); }}
        button {{
            border: 1px solid {border};
            padding: 2px 8px;
            min-height: 24px;
        }}
        button label, entry image, expander title label, expander arrow {{
            color: inherit;
            background-color: transparent;
        }}
        .today, button:hover, button:active, treeview:selected, selection, expander title:hover {{
            background-color: {selected_bg};
            color: {selected_fg};
        }}
        undershoot, overshoot {{ background-color: transparent; }}
        scrollbar slider {{ background-color: {border}; min-width: 5px; }}
    """.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    base, text = Gdk.RGBA(), Gdk.RGBA()
    base.parse(bg)
    text.parse(fg)
    return Gdk.RGBA(*[a + (b - a) * 0.11 for a, b in zip(base, text)]).to_string()


def panel(name):
    GLib.set_prgname('dwm-' + name)
    apply()
    window = Gtk.Window(title=name)
    window.set_position(Gtk.WindowPosition.CENTER_ALWAYS)
    window.set_resizable(False)
    window.set_skip_taskbar_hint(True)

    def close(widget, event):
        if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_q, Gdk.KEY_Q):
            widget.destroy()
            return True
        return False

    window.connect('key-press-event', close)
    window.connect('focus-out-event', lambda widget, event: widget.destroy())
    window.connect('destroy', lambda widget: Gtk.main_quit())
    return window
