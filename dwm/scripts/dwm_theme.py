import os

from gi.repository import Gdk, Gtk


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
            padding: 4px 8px;
            border: 1px solid {border};
            caret-color: {fg};
        }}
        entry:focus {{ border-color: {selected_bg}; }}
        button {{
            border: 1px solid {border};
            padding: 2px 8px;
            min-height: 24px;
        }}
        button label, entry image, expander title label, expander arrow {{
            color: inherit;
            background-color: transparent;
        }}
        button:hover, button:active, treeview:selected, selection, expander title:hover {{
            background-color: {selected_bg};
            color: {selected_fg};
        }}
        treeview:hover:not(:selected) {{ background-color: mix({bg}, {fg}, 0.12); }}
        scrollbar slider {{ background-color: {border}; min-width: 5px; }}
    """.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
