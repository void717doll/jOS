#!/usr/bin/env python3
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk


def children(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from children(child)


def exercise():
    try:
        window = next(w for w in Gtk.Window.list_toplevels() if w.get_title() == 'notifications')
        rows = [w for w in children(window) if isinstance(w, Gtk.Expander) and w.get_name() != 'group']
        assert len(rows) == 2
        for row, label in zip(rows, ('dismiss', 'show again')):
            assert not row.get_expanded()
            row.set_expanded(True)
            next(w for w in children(row) if isinstance(w, Gtk.Button) and w.get_label() == label).clicked()
        assert not any(isinstance(w, Gtk.Expander) for w in children(window))
    finally:
        Gtk.main_quit()


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    os.environ.update(XDG_STATE_HOME=directory, PATH=directory + ':' + os.environ['PATH'])
    helper = root / 'dwm-notifications'
    shutil.copy(Path(__file__).resolve().parents[1] / 'scripts/dwm-notifications', helper)
    (root / 'history').write_text(json.dumps([
        dict(appname='mail', summary='first', id=1, timestamp=1),
        dict(appname='mail', summary='second', id=2, timestamp=2),
    ]))
    os.chdir(root)
    ctl = root / 'dunstctl'
    ctl.write_text('#!/bin/sh\nif [ "$1" = history ]; then cat history; else echo "$*" >> actions; fi\n')
    ctl.chmod(0o755)
    GLib.idle_add(exercise)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    runpy.run_path(str(helper))
    assert (root / 'actions').read_text().splitlines() == ['history-rm 2', 'history-pop 1']
    assert len(json.loads((root / 'dwm/notifications-read.json').read_text())) == 2
