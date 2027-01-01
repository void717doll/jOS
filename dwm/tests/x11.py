#!/usr/bin/env python3
import ctypes as C
from ctypes.util import find_library
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time

project = Path(__file__).resolve().parents[1]
if not shutil.which('Xvfb'):
    raise SystemExit('x11 checks require Xvfb; install the xvfb package and rerun make check-x11')

x = C.CDLL(find_library('X11'))
test = C.CDLL(find_library('Xtst'))
D, W, I, U, L, P = C.c_void_p, C.c_ulong, C.c_int, C.c_uint, C.c_long, C.POINTER


def declare(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


declare(x, 'XOpenDisplay', D, C.c_char_p)
declare(x, 'XDefaultRootWindow', W, D)
declare(x, 'XInternAtom', W, D, C.c_char_p, I)
declare(x, 'XGetWindowProperty', I, D, W, W, L, L, I, W, P(W), P(I), P(W), P(W), P(D))
declare(x, 'XCreateSimpleWindow', W, D, W, I, I, U, U, U, W, W)
declare(x, 'XSetWindowBackground', I, D, W, W)
declare(x, 'XClearWindow', I, D, W)
declare(x, 'XCreatePixmap', W, D, W, U, U, U)
declare(x, 'XFillRectangle', I, D, W, D, I, I, U, U)
declare(x, 'XCreateGC', D, D, W, W, D)
declare(x, 'XSetForeground', I, D, D, W)
declare(x, 'XDrawPoint', I, D, W, D, I, I)
declare(x, 'XFreeGC', I, D, D)
declare(x, 'XGetImage', D, D, W, I, I, U, U, W, I)
declare(x, 'XGetPixel', W, D, I, I)
declare(x, 'XDestroyImage', I, D)
declare(x, 'XGetSelectionOwner', W, D, W)
declare(x, 'XStoreName', I, D, W, C.c_char_p)
declare(x, 'XSetWMProtocols', I, D, W, P(W), I)
declare(x, 'XSelectInput', I, D, W, L)
declare(x, 'XMapWindow', I, D, W)
declare(x, 'XChangeWindowAttributes', I, D, W, W, D)
declare(x, 'XSetTransientForHint', I, D, W, W)
declare(x, 'XChangeProperty', I, D, W, W, W, I, I, D, I)
declare(x, 'XDestroyWindow', I, D, W)
declare(x, 'XKillClient', I, D, W)
declare(x, 'XSendEvent', I, D, W, I, L, D)
declare(x, 'XGetGeometry', I, D, W, P(W), P(I), P(I), P(U), P(U), P(U), P(U))
declare(x, 'XGetInputFocus', I, D, P(W), P(I))
declare(x, 'XQueryTree', I, D, W, P(W), P(W), P(P(W)), P(U))
declare(x, 'XFree', I, D)
declare(x, 'XFlush', I, D)
declare(x, 'XGrabServer', I, D)
declare(x, 'XUngrabServer', I, D)
declare(x, 'XSync', I, D, I)
declare(x, 'XKeysymToKeycode', C.c_ubyte, D, W)
declare(x, 'XCheckTypedWindowEvent', I, D, W, I, D)
declare(x, 'XGrabKeyboard', I, D, W, I, I, I, W)
declare(x, 'XUngrabKeyboard', I, D, W)
declare(x, 'XCloseDisplay', I, D)
declare(test, 'XTestFakeKeyEvent', I, D, U, I, W)
declare(test, 'XTestFakeButtonEvent', I, D, U, I, W)
declare(test, 'XTestFakeMotionEvent', I, D, I, I, I, W)


def wait_for(condition, message):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError(message)


with tempfile.TemporaryDirectory(prefix='dwm-x11-') as directory:
    temporary = Path(directory)
    binpath = temporary / 'bin'
    binpath.mkdir()
    (binpath / 'dwm-action').symlink_to(project / 'scripts/dwm-action')
    (binpath / 'dwm-window-menu').symlink_to(project / 'scripts/dwm-window-menu')
    launches = temporary / 'launches'
    applications = temporary / 'data/applications'
    applications.mkdir(parents=True)
    for app in ('josalpha', 'josbeta'):
        (applications / f'{app}.desktop').write_text(
            f'[Desktop Entry]\nType=Application\nName={app}\nExec={binpath}/test-launch {app}\n')
    target = binpath / 'test-launch'
    target.write_text('#!/bin/sh\necho "$1" >> "$LAUNCH_LOG"\n')
    target.chmod(0o755)
    (applications / 'st.desktop').write_text(
        f'[Desktop Entry]\nType=Application\nName=terminal\nExec=st favorite\n')
    env = dict(os.environ, PATH=f'{binpath}:{project}:/usr/bin:/bin',
               LAUNCH_LOG=str(launches), XDG_DATA_HOME=str(temporary / 'data'),
               XDG_CACHE_HOME=str(temporary / 'cache'),
               XDG_STATE_HOME=str(temporary / 'state'))
    (binpath / 'dwm-launcher').symlink_to(project / 'scripts' / 'dwm-launcher')
    wm = server = compositor = None
    display = None
    readfd, writefd = os.pipe()
    try:
        with (temporary / 'xvfb.log').open('w+') as serverlog, (temporary / 'dwm.log').open('w+') as wmlog:
            server = subprocess.Popen(['Xvfb', '-displayfd', str(writefd), '-screen', '0', '1024x768x24',
                                       '-nolisten', 'tcp'], pass_fds=(writefd,), stdout=serverlog, stderr=serverlog)
            os.close(writefd)
            writefd = None
            if not select.select([readfd], [], [], 5)[0]:
                raise AssertionError('Xvfb did not start')
            number = os.read(readfd, 32).decode().strip()
            assert number.isdecimal(), 'Xvfb failed to allocate a display'
            env['DISPLAY'] = ':' + number
            display = x.XOpenDisplay(env['DISPLAY'].encode())
            assert display, 'cannot connect to the test display'
            root = x.XDefaultRootWindow(display)

            def prop(window, name):
                actual, fmt, count, remaining, data = W(), I(), W(), W(), D()
                x.XGetWindowProperty(display, window, x.XInternAtom(display, name.encode(), 0),
                                     0, 4096, 0, 0, C.byref(actual), C.byref(fmt), C.byref(count),
                                     C.byref(remaining), C.byref(data))
                if not data.value:
                    return []
                try:
                    if fmt.value == 8:
                        return C.string_at(data, count.value)
                    if fmt.value == 32:
                        return list(C.cast(data, P(W))[:count.value])
                    return []
                finally:
                    x.XFree(data)

            def menu_visible():
                return menu_window() is not None

            def menu_window():
                active = prop(root, '_NET_ACTIVE_WINDOW')
                if active and b'dusk-menu' in prop(active[0], 'WM_CLASS'):
                    return active[0]
                return None

            def find_window(name):
                parent, returned_root, children, count = W(), W(), P(W)(), U()
                # prevent windows from closing between the tree and class queries.
                x.XGrabServer(display)
                x.XQueryTree(display, root, C.byref(returned_root), C.byref(parent), C.byref(children), C.byref(count))
                try:
                    for index in range(count.value):
                        if name in prop(children[index], 'WM_CLASS'):
                            return children[index]
                    return None
                finally:
                    x.XUngrabServer(display)
                    x.XFlush(display)
                    if children:
                        x.XFree(children)

            def parent_of(window):
                parent, returned_root, children, count = W(), W(), P(W)(), U()
                x.XQueryTree(display, window, C.byref(returned_root), C.byref(parent), C.byref(children), C.byref(count))
                if children:
                    x.XFree(children)
                return parent.value

            def geometry(window):
                returned_root, left, top = W(), I(), I()
                width, height, border, depth = U(), U(), U(), U()
                assert x.XGetGeometry(display, window, C.byref(returned_root),
                                      C.byref(left), C.byref(top), C.byref(width),
                                      C.byref(height), C.byref(border), C.byref(depth))
                return left.value, top.value, width.value, height.value, border.value

            def frame_geometry(window):
                left, top, width, height, border = geometry(window)
                extents = prop(window, '_NET_FRAME_EXTENTS')
                title = extents[2] - border if len(extents) == 4 else 0
                return left, top - title, width, height + title, border

            def focused_window():
                focused, revert = W(), I()
                x.XGetInputFocus(display, C.byref(focused), C.byref(revert))
                return focused.value

            def key(symbol, down):
                code = x.XKeysymToKeycode(display, symbol)
                assert code
                test.XTestFakeKeyEvent(display, code, down, 0)
                x.XFlush(display)
                time.sleep(0.04)

            def chord(*symbols):
                for symbol in symbols:
                    key(symbol, True)
                for symbol in reversed(symbols):
                    key(symbol, False)

            def drag(left, top, dx, dy):
                test.XTestFakeMotionEvent(display, 0, left, top, 0)
                x.XFlush(display)
                time.sleep(0.05)
                test.XTestFakeButtonEvent(display, 1, True, 0)
                x.XFlush(display)
                time.sleep(0.05)
                test.XTestFakeMotionEvent(display, 0, left + dx, top + dy, 0)
                x.XFlush(display)
                time.sleep(0.05)
                test.XTestFakeButtonEvent(display, 1, False, 0)
                x.XFlush(display)

            def superdrag(left, top, dx, dy):
                key(0xffeb, True)
                drag(left, top, dx, dy)
                key(0xffeb, False)

            def window(name, width=240, height=160, floating=False, app=None, parent=None, pid=None):
                win = x.XCreateSimpleWindow(display, root, 10, 10, width, height, 0, 0, 0)
                if pid:
                    x.XChangeProperty(display, win, x.XInternAtom(display, b'_NET_WM_PID', 0),
                                      6, 32, 0, (W * 1)(pid), 1)
                if parent:
                    x.XSetTransientForHint(display, win, parent)
                if floating or app:
                    app = app or 'dolphin'
                    hint = f'{app}\0{app}\0'.encode()
                    x.XChangeProperty(display, win, x.XInternAtom(display, b'WM_CLASS', 0),
                                      31, 8, 0, hint, len(hint))
                x.XStoreName(display, win, name.encode())
                protocol = W(x.XInternAtom(display, b'WM_DELETE_WINDOW', 0))
                x.XSetWMProtocols(display, win, C.byref(protocol), 1)
                x.XSelectInput(display, win, 1)
                x.XMapWindow(display, win)
                x.XFlush(display)
                return win

            wm = subprocess.Popen([project / 'dwm'], env=env, stdout=wmlog, stderr=wmlog)
            wait_for(lambda: prop(root, '_NET_SUPPORTING_WM_CHECK'), 'dwm startup stalled')
            class ClientMessage(C.Structure):
                _fields_ = [('type', I), ('serial', W), ('send_event', I), ('display', D),
                            ('window', W), ('message_type', W), ('format', I), ('data', L * 5)]

            def restart():
                check = prop(root, '_NET_SUPPORTING_WM_CHECK')[0]
                name = x.XInternAtom(display, b'_NET_WM_NAME', 0)
                utf8 = x.XInternAtom(display, b'UTF8_STRING', 0)
                x.XChangeProperty(display, check, name, utf8, 8, 0, b'old', 3)
                chord(0xffeb, 0xffe3, ord('r'))
                wait_for(lambda: prop(prop(root, '_NET_SUPPORTING_WM_CHECK')[0], '_NET_WM_NAME') == b'dusk',
                         'dwm did not restart')
                assert wm.poll() is None, 'restart ended the session'

            for panel in ('dwm-launcher', 'dwm-notifications', 'dusk-menu'):
                popup = window('panel', app=panel)
                wait_for(lambda: popup in prop(root, '_NET_CLIENT_LIST'), 'panel missing')
                assert popup not in prop(root, '_DWM_OVERVIEW_LIST')
                restart()
                assert popup in prop(root, '_NET_CLIENT_LIST')
                assert popup not in prop(root, '_DWM_OVERVIEW_LIST')
                x.XDestroyWindow(display, popup)
                x.XFlush(display)
                wait_for(lambda: not prop(root, '_NET_CLIENT_LIST'), 'panel cleanup failed')

            curl = binpath / 'curl'
            curl.write_text('#!/bin/sh\nexit 28\n')
            curl.chmod(0o755)
            for name, args in [('dwm-calendar', []), ('dwm-weather', ['--forecast'])]:
                with subprocess.Popen([project / 'scripts' / name, *args], env=env) as popup:
                    wait_for(lambda: prop(root, '_NET_ACTIVE_WINDOW') and
                             name.encode() in prop(prop(root, '_NET_ACTIVE_WINDOW')[0], 'WM_CLASS'),
                             f'{name} panel did not open')
                    assert not prop(root, '_DWM_OVERVIEW_LIST')
                    if name == 'dwm-calendar':
                        for symbol in (0xff51, 0xff53, ord('t')):
                            chord(symbol)
                    chord(0xff1b)
                    assert popup.wait(timeout=4) == 0
            curl.unlink()

            history = temporary / 'history'
            actions = temporary / 'actions'
            history.write_text(json.dumps([
                dict(appname='mail', summary='first', id=1, timestamp=1),
                dict(appname='mail', summary='second', id=2, timestamp=2),
            ]))
            ctl = binpath / 'dunstctl'
            ctl.write_text(f'#!/bin/sh\nif [ "$1" = history ]; then cat "{history}"; else echo "$*" >> "{actions}"; fi\n')
            ctl.chmod(0o755)
            helper = binpath / 'dwm-notifications'
            shutil.copy(project / 'scripts' / helper.name, helper)
            shutil.copy(project / 'scripts/dwm_panel.py', binpath)
            with subprocess.Popen([helper], env=env) as popup:
                try:
                    wait_for(lambda: b'dwm-notifications' in prop(focused_window(), 'WM_CLASS'),
                             'notification panel missing')
                    panel = focused_window()
                    left, top, width, height, _ = geometry(panel)
                    row = height // 3
                    for number, col in enumerate((5, 3)):
                        drag(left + width // 2, top + row * 3 // 2, 0, 0)
                        wait_for(lambda: geometry(panel)[3] == row * (4 - number), 'expand failed')
                        drag(left + width * col // 6, top + row * 5 // 2, 0, 0)
                        wait_for(lambda: geometry(panel)[3] == row * (2 - number), 'action failed')
                    assert actions.read_text().splitlines() == ['history-rm 2', 'history-pop 1']
                    assert len(json.loads((temporary / 'state/dwm/notifications-read.json').read_text())) == 2
                    chord(0xff1b)
                    assert popup.wait(timeout=3) == 0
                finally:
                    if popup.poll() is None:
                        popup.terminate()

            overview = project / 'dwm-overview'
            assert subprocess.run([overview], env=env).returncode == 1, 'missing list fallback'
            if shutil.which('picom'):
                compositor = subprocess.Popen(['picom', '--config', '/dev/null', '--backend', 'xrender'],
                                              env=env, stdout=wmlog, stderr=wmlog)
                manager = x.XInternAtom(display, b'_NET_WM_CM_S0', 0)
                wait_for(lambda: x.XGetSelectionOwner(display, manager), 'compositor startup failed')
                resources = b'dwm.seltitlebackground: #315579\n'
                resource_atom = x.XInternAtom(display, b'RESOURCE_MANAGER', 0)
                x.XChangeProperty(display, root, resource_atom, 31, 8, 0, resources, len(resources))
                wallpaper = W(x.XCreatePixmap(display, root, 1024, 768, 24))
                gc = x.XCreateGC(display, wallpaper, 0, None)
                x.XSetForeground(display, gc, 0xffffff)
                x.XFillRectangle(display, wallpaper, gc, 0, 0, 1024, 768)
                x.XFreeGC(display, gc)
                x.XChangeProperty(display, root, x.XInternAtom(display, b'_XROOTPMAP_ID', 0),
                                  20, 32, 0, C.byref(wallpaper), 1)
                sample = window('preview')
                wait_for(lambda: focused_window() == sample, 'preview window missing')
                x.XSetWindowBackground(display, sample, 0xcc3311)
                x.XClearWindow(display, sample)
                chord(0xffeb, ord('2'))
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'overview did not open')
                grid = find_window(b'dwm-overview')

                def pixel(px=512, py=384):
                    image = x.XGetImage(display, grid, px, py, 1, 1, 0xffffffff, 2)
                    color = x.XGetPixel(image, 0, 0)
                    x.XDestroyImage(image)
                    return color

                wait_for(lambda: pixel(512, 100) == 0x315579, 'overview ignored the dwm title color')
                wait_for(lambda: pixel() == 0xcc3311, 'off-workspace snapshot missing')
                assert pixel(10, 384) == 0x666666, 'wallpaper was not dimmed'
                assert pixel(512, 45) == 0xcc3311, 'workspace thumbnail missing'
                x.XSetWindowBackground(display, sample, 0x1166cc)
                x.XClearWindow(display, sample)
                x.XFlush(display)
                time.sleep(0.2)
                assert pixel() == 0xcc3311, 'video frame changed while overview was open'
                right = max(xpos for xpos in range(512, 1024, 4) if pixel(xpos, 384) == 0xcc3311)
                top = min(ypos for ypos in range(125, 384, 4) if pixel(512, ypos) == 0xcc3311)
                assert right < 950 and top > 80, "preview looks fullscreen"
                test.XTestFakeMotionEvent(display, 0, right - 12, top + 12, 0)
                test.XTestFakeButtonEvent(display, 1, True, 0)
                test.XTestFakeButtonEvent(display, 1, False, 0)
                x.XFlush(display)
                event = C.create_string_buffer(192)
                wait_for(lambda: x.XCheckTypedWindowEvent(display, sample, 33, event),
                         'overview close button missed its target')
                x.XDestroyWindow(display, sample)
                x.XFlush(display)
                wait_for(lambda: not find_window(b'dwm-overview'), 'empty overview stayed open')
                chord(0xffeb, ord('1'))
                wide = window('wide', 600, 300, floating=True)
                tall = window('tall', 180, 360, floating=True)
                wait_for(lambda: focused_window() == tall, 'second preview missing')
                for win, color in ((wide, 0x558822), (tall, 0x224488)):
                    x.XSetWindowBackground(display, win, color)
                    x.XClearWindow(display, win)
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'second overview did not open')
                grid = find_window(b'dwm-overview')
                wait_for(lambda: pixel(670, 384) == 0x558822 and pixel(850, 384) == 0x224488,
                         'landscape preview did not get more room than the portrait preview')
                # a full repaint would overwrite this marker on the unchanged preview.
                time.sleep(0.2)
                gc = x.XCreateGC(display, grid, 0, None)
                x.XSetForeground(display, gc, 0xff00ff)
                x.XDrawPoint(display, grid, gc, 850, 384)
                x.XFreeGC(display, gc)
                x.XSetWindowBackground(display, wide, 0x882244)
                x.XClearWindow(display, wide)
                x.XFlush(display)
                assert pixel(670, 384) == 0x558822, 'snapshot was repainted'
                time.sleep(0.25)
                assert pixel(850, 384) == 0xff00ff, 'idle preview was repainted'
                chord(0xffe3, ord('f'))
                chord(ord('w'))
                wait_for(lambda: pixel() == 0x558822, 'search did not retain the frozen preview')
                assert find_window(b'dwm-overview') == grid and not menu_visible()
                chord(ord('z'))
                wait_for(lambda: pixel() != 0x558822, 'no-match query kept stale previews')
                chord(0xff08)
                wait_for(lambda: pixel() == 0x558822, 'backspace failed to restore the result')
                chord(0xff1b)
                wait_for(lambda: pixel(850, 384) == 0x224488, 'escape did not clear search')
                chord(0xff1b)
                wait_for(lambda: not find_window(b'dwm-overview'), 'escape did not dismiss previews')
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'overview did not reopen')
                grid = find_window(b'dwm-overview')
                wait_for(lambda: pixel(670, 384) == 0x882244, 'reopened overview kept an old frame')
                chord(ord('t'))
                chord(0xff0d)
                wait_for(lambda: focused_window() == tall and not find_window(b'dwm-overview'),
                         'typing and enter did not activate a match')
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'overview did not reopen for mouse search')
                test.XTestFakeMotionEvent(display, 0, 512, 100, 0)
                for button in (1, 3):
                    test.XTestFakeButtonEvent(display, button, True, 0)
                    test.XTestFakeButtonEvent(display, button, False, 0)
                    x.XFlush(display)
                    time.sleep(0.1)
                    if button == 1:
                        assert find_window(b'dwm-overview') and not menu_visible()
                wait_for(lambda: not find_window(b'dwm-overview'), 'right click did not dismiss search')
                chord(0xffeb, ord('2'))
                other = window('other')
                wait_for(lambda: focused_window() == other, 'second workspace missing')
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'workspace overview missing')
                grid = find_window(b'dwm-overview')
                test.XTestFakeMotionEvent(display, 0, 450, 45, 0)
                test.XTestFakeButtonEvent(display, 1, True, 0)
                test.XTestFakeButtonEvent(display, 1, False, 0)
                x.XFlush(display)
                wait_for(lambda: pixel(670, 384) == 0x882244 and pixel(850, 384) == 0x224488,
                         'workspace filter failed')
                chord(0xff1b)
                wait_for(lambda: not find_window(b'dwm-overview'), 'workspace filter stuck')
                chord(0xffeb, ord('1'))
                extra = [window(f'extra{i}', floating=True) for i in range(11)]
                wait_for(lambda: focused_window() == extra[-1], 'second page missing')
                # move the second workspace to the end of the client list.
                x.XDestroyWindow(display, other)
                chord(0xffeb, ord('2'))
                other = window('offpage', app='Editor')
                wait_for(lambda: focused_window() == other, 'offpage window missing')
                x.XSetWindowBackground(display, other, 0x118822)
                x.XClearWindow(display, other)
                chord(0xffeb, ord('w'))
                wait_for(lambda: find_window(b'dwm-overview'), 'paged overview missing')
                grid = find_window(b'dwm-overview')
                wait_for(lambda: pixel(512, 100) == 0x315579, 'paged overview not ready')
                assert pixel(580, 45) != 0x118822, 'strip captured an unseen window'
                x.XSetWindowBackground(display, other, 0x339977)
                x.XClearWindow(display, other)
                chord(ord('o'))
                chord(ord('f'))
                wait_for(lambda: pixel() == 0x339977 and pixel(580, 45) == 0x339977,
                         'workspace strip did not reuse the first visible snapshot')
                chord(0xff1b)
                chord(0xff1b)
                wait_for(lambda: not find_window(b'dwm-overview'), 'paged overview stayed open')
                for win in extra:
                    x.XDestroyWindow(display, win)
                x.XFlush(display)
                wait_for(lambda: len(prop(root, '_NET_CLIENT_LIST')) == 3, 'stale batch client list')
                assert focused_window() == other, 'background closes changed focus'
                x.XDestroyWindow(display, other)
                chord(0xffeb, ord('1'))
                x.XDestroyWindow(display, wide)
                x.XDestroyWindow(display, tall)
                x.XChangeProperty(display, root, resource_atom, 31, 8, 0, b'', 0)
                compositor.terminate()
                compositor.wait(timeout=3)
                print('frozen previews, inline search and close button: passed')
            def bar_pixel(px, py):
                image = x.XGetImage(display, root, px, py, 1, 1, 0xffffffff, 2)
                color = x.XGetPixel(image, 0, 0)
                x.XDestroyImage(image)
                return color

            resource_atom = x.XInternAtom(display, b'RESOURCE_MANAGER', 0)
            palette = b'dwm.selbackground: #315579\ndwm.background: #232425\n'
            x.XChangeProperty(display, root, resource_atom, 31, 8, 0, palette, len(palette))
            wait_for(lambda: bar_pixel(8, 767) == 0x315579, 'active workspace highlight ignored theme')
            assert bar_pixel(8, 764) == 0x315579
            for app in ('dolphin', 'Editor'):
                chord(0xffeb, ord('2'))
                remote = window('remote', app=app)
                wait_for(lambda: focused_window() == remote, 'remote window missing')
                chord(0xffeb, ord('1'))
                older = window('older', app='Startup')
                wait_for(lambda: focused_window() == older, 'startup window missing')
                hint = f'older\0{app}\0'.encode()
                x.XChangeProperty(display, older, x.XInternAtom(display, b'WM_CLASS', 0),
                                  31, 8, 0, hint, len(hint))
                unrelated = window('unrelated', app='Other')
                newest = window('newest', app=app)
                wait_for(lambda: focused_window() == newest, 'newest window missing')
                x.XDestroyWindow(display, newest)
                x.XFlush(display)
                wait_for(lambda: focused_window() == older, 'close skipped the next matching window')
                newest = window('newest', app=app)
                wait_for(lambda: focused_window() == newest, 'second matching window missing')
                icon = (W * 3)(1, 1, 0xffed472a)
                x.XChangeProperty(display, newest, x.XInternAtom(display, b'_NET_WM_ICON', 0),
                                  6, 32, 0, icon, 3)

                def icon_position(color=0xed472a):
                    image = x.XGetImage(display, root, 0, 755, 1024, 1, 0xffffffff, 2)
                    pos = next((i for i in range(1024) if x.XGetPixel(image, i, 0) == color), None)
                    x.XDestroyImage(image)
                    return pos

                x.XChangeProperty(display, unrelated, x.XInternAtom(display, b'_NET_WM_ICON', 0),
                                  6, 32, 0, (W * 3)(1, 1, 0xff30dd33), 3)
                wait_for(lambda: icon_position() and icon_position(0x30dd33), 'taskbar icons missing')
                before = geometry(newest), geometry(unrelated)
                pos = icon_position()
                otherpos = icon_position(0x30dd33)
                drag(pos + 4, 755, otherpos - pos, 0)
                time.sleep(0.05)
                assert icon_position(0x30dd33) == otherpos, 'drag reordered taskbar apps'
                assert before == (geometry(newest), geometry(unrelated))
                if focused_window() != newest:
                    chord(0xffe9, 0xff09)
                    wait_for(lambda: focused_window() == newest, 'could not restore group focus')
                pos = icon_position()
                test.XTestFakeMotionEvent(display, 0, pos, 755, 0)
                x.XFlush(display)
                wait_for(lambda: find_window(b'dwm-preview'), 'group hover did not open')
                assert geometry(find_window(b'dwm-preview'))[2] == 480
                assert focused_window() == newest
                def click_preview(button):
                    preview = find_window(b'dwm-preview')
                    left, top, width, height, border = geometry(preview)
                    test.XTestFakeMotionEvent(display, 0, pos, top + height + 3, 0)
                    x.XFlush(display)
                    time.sleep(0.05)
                    test.XTestFakeMotionEvent(display, 0, left + width * 3 // 4, top + height // 2, 0)
                    x.XFlush(display)
                    time.sleep(0.3)
                    assert find_window(b'dwm-preview') == preview, 'preview vanished under pointer'
                    test.XTestFakeButtonEvent(display, button, True, 0)
                    test.XTestFakeButtonEvent(display, button, False, 0)
                    x.XFlush(display)
                    wait_for(lambda: not find_window(b'dwm-preview'), 'preview stayed after click')

                click_preview(2)
                event = C.create_string_buffer(192)
                wait_for(lambda: x.XCheckTypedWindowEvent(display, older, 33, event),
                         'middle click missed background preview')
                assert C.cast(event, P(ClientMessage)).contents.data[0] == x.XInternAtom(display, b'WM_DELETE_WINDOW', 0)
                assert not x.XCheckTypedWindowEvent(display, newest, 33, event)
                assert focused_window() == newest
                test.XTestFakeMotionEvent(display, 0, pos, 755, 0)
                x.XFlush(display)
                wait_for(lambda: find_window(b'dwm-preview'), 'group preview did not reopen')
                click_preview(1)
                wait_for(lambda: focused_window() == older, 'click missed background preview')
                chord(0xffe9, 0xff09)
                wait_for(lambda: focused_window() == newest, 'could not restore group focus')
                test.XTestFakeMotionEvent(display, 0, pos, 755, 0)
                x.XFlush(display)
                wait_for(lambda: find_window(b'dwm-preview'), 'group preview missing after focus')
                test.XTestFakeMotionEvent(display, 0, 8, 755, 0)
                x.XFlush(display)
                wait_for(lambda: not find_window(b'dwm-preview'), 'preview stayed over workspace numbers')
                test.XTestFakeMotionEvent(display, 0, pos, 755, 0)
                test.XTestFakeButtonEvent(display, 3, True, 0)
                test.XTestFakeButtonEvent(display, 3, False, 0)
                x.XFlush(display)
                wait_for(menu_visible, 'taskbar group menu missing')
                chord(0xff54)
                chord(0xff0d)
                event = C.create_string_buffer(192)
                for win in (older, newest):
                    wait_for(lambda: x.XCheckTypedWindowEvent(display, win, 33, event),
                             'group close missed a matching window')
                for win in (remote, unrelated):
                    assert not x.XCheckTypedWindowEvent(display, win, 33, event), 'group close leaked'
                for win in (older, newest, unrelated, remote):
                    x.XDestroyWindow(display, win)
                x.XFlush(display)
            x.XChangeProperty(display, root, resource_atom, 31, 8, 0, b'', 0)
            crowded = [window(f'window {i}', app=f'App{i}') for i in range(28)]
            wait_for(lambda: focused_window() == crowded[-1], 'crowded bar did not settle')
            x.XChangeProperty(display, crowded[0], x.XInternAtom(display, b'_NET_WM_ICON', 0),
                              6, 32, 0, icon, 3)
            test.XTestFakeMotionEvent(display, 0, 500, 755, 0)
            test.XTestFakeButtonEvent(display, 4, True, 0)
            test.XTestFakeButtonEvent(display, 4, False, 0)
            x.XFlush(display)
            wait_for(icon_position, 'scrolling did not reveal overflow tasks')
            drag(icon_position() + 3, 755, 0, 0)
            wait_for(lambda: focused_window() == crowded[0], 'overflow task did not activate')
            for win in crowded:
                x.XDestroyWindow(display, win)
            x.XFlush(display)
            wait_for(lambda: not prop(root, '_NET_CLIENT_LIST'), 'overflow cleanup failed')
            terminal = binpath / 'st'
            terminal.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$LAUNCH_LOG"\n')
            terminal.chmod(0o755)
            chord(0xffeb, ord('t'))
            wait_for(launches.exists, 'scratchpad did not launch')
            assert launches.read_text().strip() == '-c dwm-scratchpad'
            scratch = window('scratch', app='dwm-scratchpad')
            wait_for(lambda: focused_window() == scratch, 'scratchpad did not focus')
            chord(0xffeb, ord('t'))
            wait_for(lambda: geometry(scratch)[0] < 0, 'scratchpad did not hide')
            restart()
            chord(0xffeb, ord('2'))
            chord(0xffeb, ord('t'))
            wait_for(lambda: focused_window() == scratch and geometry(scratch)[0] >= 0,
                     'scratchpad did not follow workspace')
            assert prop(scratch, '_NET_WM_DESKTOP') == [1]
            assert len(launches.read_text().splitlines()) == 1
            x.XDestroyWindow(display, scratch)
            chord(0xffeb, ord('1'))
            launches.unlink()
            terminal.unlink()
            if os.uname().sysname == 'Linux':
                term = window('shell', app='St', pid=os.getppid())
                wait_for(lambda: focused_window() == term, 'terminal focus failed')
                frame = geometry(term)
                gui = window('viewer', app='Viewer', pid=os.getpid())
                wait_for(lambda: geometry(term)[0] < 0 and geometry(gui) == frame,
                         'child did not replace terminal')
                restart()
                wait_for(lambda: focused_window() == gui, 'restart lost graphical child')
                chord(0xffe3, 0xff09)
                event = C.create_string_buffer(192)
                wait_for(lambda: x.XCheckTypedWindowEvent(display, gui, 2, event),
                         'swallowing intercepted app shortcuts')
                x.XDestroyWindow(display, gui)
                x.XFlush(display)
                wait_for(lambda: focused_window() == term and geometry(term) == frame,
                         'terminal did not return after child closed')
                x.XDestroyWindow(display, term)
                x.XFlush(display)
            first, second = window('first'), window('second')
            wait_for(lambda: len(prop(root, '_NET_CLIENT_LIST')) == 2, 'startup windows were not managed')
            wait_for(lambda: prop(root, '_NET_ACTIVE_WINDOW') == [second], 'startup focus stalled')
            wait_for(lambda: prop(second, '_NET_FRAME_EXTENTS') == [1, 1, 33, 1],
                     'ordinary window has no berry frame')
            chord(0xffeb, 0xffe3, ord('t'))
            wait_for(lambda: geometry(second)[0] < geometry(first)[0], 'tile layout missing')
            left, right = geometry(second), geometry(first)
            chord(0xffeb, ord('3'))
            tray_atom = x.XInternAtom(display, b'_NET_SYSTEM_TRAY_S0', 0)
            tray = x.XGetSelectionOwner(display, tray_atom)
            icon = x.XCreateSimpleWindow(display, root, 0, 0, 16, 16, 0, 0, 0)
            embed = x.XInternAtom(display, b'_XEMBED_INFO', 0)
            x.XChangeProperty(display, icon, embed, embed, 32, 0, (W * 2)(0, 1), 2)
            dock = ClientMessage(type=33, display=display, window=tray, format=32,
                                 message_type=x.XInternAtom(display, b'_NET_SYSTEM_TRAY_OPCODE', 0))
            dock.data[2] = icon
            x.XSendEvent(display, tray, 0, 0, C.byref(dock))
            x.XFlush(display)
            wait_for(lambda: parent_of(icon) == tray, 'tray icon missing')
            hidden = window('hidden')
            wait_for(lambda: focused_window() == hidden, 'minimize target missing')
            chord(0xffeb, 0xff56)
            wait_for(lambda: geometry(hidden)[0] < 0, 'minimize failed')
            floating = window('floating', floating=True)
            wait_for(lambda: focused_window() == floating, 'floating window missing')
            chord(0xffeb, 0xff53)
            snapped = geometry(floating)
            for _ in range(2):
                restart()
                wait_for(lambda: prop(root, '_NET_ACTIVE_WINDOW') == [floating] and focused_window() == floating,
                         'restart lost active workspace')
            assert parent_of(icon) == x.XGetSelectionOwner(display, tray_atom) != root
            assert icon not in prop(root, '_NET_CLIENT_LIST'), 'tray icon became an app window'
            assert geometry(hidden)[0] < 0 and prop(hidden, 'WM_STATE')[0] == 3
            x.XDestroyWindow(display, icon)
            x.XDestroyWindow(display, hidden)
            assert geometry(floating) == snapped, 'restart moved the floating window'
            assert prop(floating, '_NET_WM_DESKTOP') == [2]
            assert prop(first, '_NET_WM_DESKTOP') == [0] and geometry(first)[0] < 0
            chord(0xffeb, 0xff53)
            assert geometry(floating) != snapped, 'restart lost snap restore geometry'
            x.XDestroyWindow(display, floating)
            chord(0xffeb, ord('1'))
            wait_for(lambda: focused_window() == second, 'restart lost focus history')
            assert geometry(second) == left and geometry(first) == right, 'restart reordered tiles'
            chord(0xffeb, 0xff53)
            wait_for(lambda: geometry(second) == right and geometry(first) == left,
                     'super+right did not swap tiles')
            chord(0xffeb, 0xff53)
            assert geometry(second) == right and focused_window() == second
            chord(0xffeb, 0xff51)
            wait_for(lambda: geometry(second) == left and geometry(first) == right,
                     'super+left did not restore tiles')
            third = window('third')
            wait_for(lambda: focused_window() == third, 'third tile missing')
            chord(0xffeb, 0xff53)
            wait_for(lambda: geometry(third)[0] > geometry(second)[0], 'stack swap failed')
            top, bottom = geometry(third), geometry(first)
            chord(0xffeb, 0xff54)
            wait_for(lambda: geometry(third) == bottom and geometry(first) == top,
                     'super+down did not swap tiles')
            chord(0xffeb, 0xff52)
            wait_for(lambda: geometry(third) == top and geometry(first) == bottom,
                     'super+up did not restore tiles')
            x.XDestroyWindow(display, third)
            x.XFlush(display)
            wait_for(lambda: focused_window() == second, 'focus lost after tile swap')
            def pick(keys):
                picker = subprocess.Popen(['dusk-menu', '-i', '-p', 'actions'], env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                picker.stdin.write('cancel\nFocus this app\nclose all\n'.encode())
                picker.stdin.close()
                wait_for(menu_visible, 'action menu missing')
                assert menu_window() not in prop(root, '_DWM_OVERVIEW_LIST')
                for keysym in keys:
                    if isinstance(keysym, tuple):
                        chord(*keysym)
                    else:
                        chord(keysym)
                return picker.wait(timeout=3), picker.stdout.read()

            assert pick([0xff1b]) == (1, b'')
            assert pick([ord('f'), 0xff0d]) == (0, b'Focus this app\n')
            ctrl_backspace = (0xffe3, 0xff08)
            assert pick([ctrl_backspace, *map(ord, 'f bad  '), ctrl_backspace, 0xff0d]) == (0, b'Focus this app\n')
            assert pick([ord('z'), 0xff0d, 0xff1b]) == (1, b'')
            for button in (0, 1, 2):
                picker = subprocess.Popen(['dusk-menu', '-l', '1', '-close'], env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                picker.stdin.write(b'first\n')
                picker.stdin.close()
                wait_for(menu_visible, 'window picker did not appear')
                if button:
                    left, top, width, height, _ = geometry(menu_window())
                    pos = width - 8 if button == 1 else width // 2
                    test.XTestFakeMotionEvent(display, 0, left + pos, top + height * 3 // 4, 0)
                    test.XTestFakeButtonEvent(display, button, True, 0)
                    test.XTestFakeButtonEvent(display, button, False, 0)
                    x.XFlush(display)
                else:
                    chord(0xffe3, ord('q'))
                assert picker.wait(timeout=3) == 2 and picker.stdout.read() == b'first\n'
            subprocess.run([project / 'dwm', '-close', hex(first)], env=env, check=True)
            event = C.create_string_buffer(192)
            wait_for(lambda: x.XCheckTypedWindowEvent(display, first, 33, event),
                     'window close request did not reach the selected client')
            assert focused_window() == second
            class Attributes(C.Structure):
                _fields_ = [('background', W), ('pixel', W), ('border', W), ('borderpixel', W),
                            ('bitgravity', I), ('gravity', I), ('backing', I), ('planes', W),
                            ('backpixel', W), ('save', I), ('events', L), ('propagate', L),
                            ('override_redirect', I), ('colormap', W), ('cursor', W)]

            def popup(kind):
                win = x.XCreateSimpleWindow(display, root, 10, 10, 120, 60, 0, 0, 0)
                attrs = Attributes(override_redirect=1)
                x.XChangeWindowAttributes(display, win, 1 << 9, C.byref(attrs))
                x.XSetTransientForHint(display, win, second)
                atom = W(x.XInternAtom(display, b'_NET_WM_WINDOW_TYPE_' + kind, 0))
                x.XChangeProperty(display, win, x.XInternAtom(display, b'_NET_WM_WINDOW_TYPE', 0),
                                  4, 32, 0, C.byref(atom), 1)
                x.XSelectInput(display, win, 1 << 17)
                x.XMapWindow(display, win)
                x.XSync(display, False)
                return win

            def dismissed(win):
                return x.XCheckTypedWindowEvent(display, win, 18, C.create_string_buffer(192))

            prompt = popup(b'UTILITY')
            alert = popup(b'NOTIFICATION')
            assert not dismissed(prompt)
            chord(0xffeb, ord('2'))
            wait_for(lambda: dismissed(prompt), 'popup followed its hidden parent to another workspace')
            late = popup(b'UTILITY')
            wait_for(lambda: dismissed(late), 'popup opened on a hidden workspace')
            assert not dismissed(alert), 'desktop notification was dismissed'
            for win in (prompt, late, alert):
                x.XDestroyWindow(display, win)
            chord(0xffeb, ord('1'))
            wait_for(lambda: focused_window() == second, 'workspace focus was not restored')

            # the first drag must focus the client and reach the app in one gesture.
            event = C.create_string_buffer(192)
            for target in (first, first, second):
                x.XSelectInput(display, target, 1 | (1 << 2) | (1 << 3) | (1 << 8))
                left, top, width, height, _ = geometry(target)
                previous = focused_window()
                test.XTestFakeMotionEvent(display, 0, left + 40, top + 40, 0)
                x.XSync(display, False)
                time.sleep(0.05)
                assert focused_window() == previous, 'hover stole focus'
                drag(left + 40, top + 40, 20, 10)
                for kind in (4, 6, 5):
                    wait_for(lambda: x.XCheckTypedWindowEvent(display, target, kind, event),
                             f'app missed drag event {kind}')
                wait_for(lambda: focused_window() == target, 'click did not focus app')
                x.XSelectInput(display, target, 1)
            chord(0xffeb, 0xffe3, ord(' '))
            wait_for(lambda: geometry(second)[4] == 1, 'floating border does not match tiled windows')
            for side in ('left', 'right', 'top', 'bottom'):
                left, top, width, height, border = frame_geometry(second)
                if side == 'left':
                    drag(left - 3, top + border + height // 2, 20, 0)
                    expected = (left + 20, top, width - 20, height, border)
                elif side == 'right':
                    drag(left + 2 * border + width + 3, top + border + height // 2, -20, 0)
                    expected = (left, top, width - 20, height, border)
                elif side == 'top':
                    drag(left + border + width // 2, top - 3, 0, 20)
                    expected = (left, top + 20, width, height - 20, border)
                else:
                    drag(left + border + width // 2, top + 2 * border + height + 3, 0, -20)
                    expected = (left, top, width, height - 20, border)
                wait_for(lambda: frame_geometry(second) == expected, f'{side} border did not shrink the window')
            left, top, width, height, border = frame_geometry(second)
            drag(left + width // 2, top + 10, 15, 10)
            wait_for(lambda: frame_geometry(second) == (left + 15, top + 10, width, height, border),
                     'blank berry bar did not move the window')
            before = frame_geometry(second)
            for _ in range(2):
                drag(before[0] + 50, before[1] + 12, 0, 0)
            time.sleep(0.05)
            assert frame_geometry(second) == before, 'double-click changed window geometry'
            chord(0xffeb, 0xff55)
            wait_for(lambda: frame_geometry(second)[2] == 1022, 'maximize shortcut failed')
            test.XTestFakeMotionEvent(display, 0, 50, 12, 0)
            test.XTestFakeButtonEvent(display, 3, True, 0)
            test.XTestFakeButtonEvent(display, 3, False, 0)
            x.XFlush(display)
            wait_for(menu_visible, 'title action menu missing')
            chord(0xff0d)
            wait_for(lambda: frame_geometry(second) == before, 'title menu did not restore geometry')
            chord(0xffeb, 0xffe3, ord(' '))
            wait_for(lambda: geometry(second)[4] == 1, 'tiled border was not restored')
            x.XSync(display, 1)
            chord(ord('a'))
            event = C.create_string_buffer(192)
            wait_for(lambda: x.XCheckTypedWindowEvent(display, second, 2, event), 'ordinary typing was swallowed')
            background = window('background', floating=True)
            wait_for(lambda: background in prop(root, '_NET_CLIENT_LIST'), 'background window missing')
            message = ClientMessage(type=33, display=display, window=background, format=32,
                                    message_type=x.XInternAtom(display, b'_NET_ACTIVE_WINDOW', 0))
            x.XSendEvent(display, root, 0, 1 << 20, C.byref(message))
            chord(ord('b'))
            assert focused_window() == second, 'background window interrupted typing'
            assert x.XCheckTypedWindowEvent(display, second, 2, event), 'typed key went to the wrong app'
            message.data[0] = 2
            x.XSendEvent(display, root, 0, 1 << 20, C.byref(message))
            x.XFlush(display)
            wait_for(lambda: focused_window() == background, 'explicit switch was blocked')
            x.XDestroyWindow(display, background)
            x.XFlush(display)
            wait_for(lambda: focused_window() == second, 'typing window did not regain focus')
            chord(ord('c'))
            dialog = window('save', parent=second)
            wait_for(lambda: focused_window() == dialog, 'active dialog was blocked')
            x.XDestroyWindow(display, dialog)
            x.XFlush(display)
            wait_for(lambda: focused_window() == second, 'dialog did not restore focus')
            chord(ord('d'))
            time.sleep(1.1)
            later = window('later')
            wait_for(lambda: focused_window() == later, 'typing protection did not expire')
            x.XDestroyWindow(display, later)
            x.XFlush(display)
            wait_for(lambda: focused_window() == second, 'focus did not return')
            chord(0xffeb, ord('a'))
            def launcher_visible():
                active = prop(root, '_NET_ACTIVE_WINDOW')
                return bool(active and b'dwm-launcher' in prop(active[0], 'WM_CLASS'))

            assert not launcher_visible(), 'a meta chord opened the launcher'
            terminal.write_text('#!/bin/sh\necho "$1" >> "$LAUNCH_LOG"\n')
            terminal.chmod(0o755)
            chord(0xffeb, ord(' '))
            wait_for(launcher_visible, 'launcher did not open for favorites')
            chord(0xff0d)
            wait_for(launches.exists, 'first favorite did not launch')
            assert launches.read_text().strip() == 'favorite'
            launches.unlink()
            for cancel in (0xffeb, 0xff1b):
                chord(0xffeb, ord(' '))
                wait_for(launcher_visible, 'super+space did not open the launcher')
                chord(cancel)
                wait_for(lambda: not launcher_visible(), 'launcher did not close')
            assert not launches.exists()
            chord(0xffeb, ord(' '))
            wait_for(launcher_visible, 'launcher did not reopen')
            for letter in 'jos':
                chord(ord(letter))
            chord(0xff54)
            chord(0xff0d)
            wait_for(launches.exists, 'launcher did not run the desktop entry')
            assert launches.read_text().splitlines() == ['josbeta']
            chord(0xffeb, ord(' '))
            wait_for(launcher_visible, 'launcher did not reopen for mouse input')
            for letter in 'josalpha':
                chord(ord(letter))
            time.sleep(0.15)
            left, top, width, height, _ = geometry(prop(root, '_NET_ACTIVE_WINDOW')[0])
            drag(left + width // 2, top + 42, 0, 0)
            wait_for(lambda: launches.read_text().splitlines() == ['josbeta', 'josalpha'],
                     'click did not launch the selected app')
            for _ in range(3):
                chord(0xffe9, 0xff09)
                assert x.XGrabKeyboard(display, root, 0, 1, 1, 0) == 0, 'alt-tab left the keyboard grabbed'
                x.XUngrabKeyboard(display, 0)
                x.XFlush(display)
            chord(0xffe3, 0xffe9, 0xffff)
            wait_for(menu_visible, 'logout menu did not appear')
            third = window('created during logout')
            wait_for(lambda: third in prop(root, '_NET_CLIENT_LIST'), 'logout blocked window management')
            chord(0xff1b)
            wait_for(lambda: not menu_visible(), 'logout cancel did not release input')
            x.XSetWindowBackground(display, third, 0xcc3311)
            x.XClearWindow(display, third)
            key(0xffe9, True)
            key(0xff09, True)
            key(0xff09, False)
            wait_for(lambda: find_window(b'dwm-switcher'), 'alt-tab switcher did not open')
            switcher = find_window(b'dwm-switcher')
            assert geometry(switcher)[3] > 100, 'missing preview area'
            sx, sy, width, height, _ = geometry(switcher)
            def first_preview():
                return bar_pixel(sx + width // 6, sy + height // 2)
            wait_for(lambda: first_preview() == 0xcc3311, "alt-tab snapshot missing")
            x.XSetWindowBackground(display, third, 0x1166cc)
            x.XClearWindow(display, third)
            chord(0xff09)
            time.sleep(0.08)
            assert first_preview() == 0xcc3311, "alt-tab recaptured a playing window"
            x.XDestroyWindow(display, first)
            x.XFlush(display)
            key(0xffe9, False)
            wait_for(lambda: len(prop(root, '_NET_CLIENT_LIST')) == 2, 'closing a switcher window stalled dwm')
            assert x.XGrabKeyboard(display, root, 0, 1, 1, 0) == 0, 'closing a switcher window left input grabbed'
            x.XUngrabKeyboard(display, 0)
            assert wm.poll() is None, 'dwm crashed'

            def visible(w):
                return geometry(w)[0] >= 0

            def group():
                chord(0xffeb, 0xffe1, ord('='))

            def detach():
                chord(0xffeb, 0xffe1, ord('-'))

            def check_pair():
                return visible(second) != visible(third)

            group()
            wait_for(check_pair, 'group must occupy a single layout slot')
            assert parent_of(second) == parent_of(third) == root
            assert set(prop(root, '_NET_CLIENT_LIST')) == {second, third}
            selected = focused_window()
            other = third if selected == second else second
            assert selected in (second, third)
            assert prop(root, '_DWM_OVERVIEW_LIST') == [selected]
            frame = geometry(selected)
            assert prop(selected, '_NET_FRAME_EXTENTS') == [1, 1, 33, 1]
            def title_pixel(w, fraction):
                left, top, width, _, _ = geometry(w)
                image = x.XGetImage(display, root, left + int(width * fraction), top - 28, 1, 1, 0xffffffff, 2)
                pixel = x.XGetPixel(image, 0, 0)
                x.XDestroyImage(image)
                return pixel

            wait_for(lambda: title_pixel(selected, .25) != title_pixel(selected, .75),
                     'tab strip did not highlight the active window')
            x.XChangeProperty(display, root, resource_atom, 31, 8, 0, palette, len(palette))
            wait_for(lambda: title_pixel(selected, .25) == 0x315579, 'tab did not inherit bar palette')
            custom = palette + b'dwm.seltitlebackground: #617283\n'
            x.XChangeProperty(display, root, resource_atom, 31, 8, 0, custom, len(custom))
            wait_for(lambda: title_pixel(selected, .25) == 0x617283, 'tab theme override failed')
            assert bar_pixel(8, 767) == 0x315579
            x.XChangeProperty(display, root, resource_atom, 31, 8, 0, b'', 0)
            chord(0xffeb, 0xffe1, 0xff53)
            wait_for(lambda: focused_window() == other, 'next tab did not get focus')
            assert geometry(other) == frame and not visible(selected)
            wait_for(lambda: prop(root, '_DWM_OVERVIEW_LIST') == [other], 'overview kept inactive tab')
            chord(0xffe3, 0xff09)
            wait_for(lambda: focused_window() == selected, 'ctrl+tab did not switch back')
            restart()
            wait_for(lambda: focused_window() == selected and check_pair(), 'restart lost tab group')
            chord(0xffe3, 0xffe1, 0xff09)
            wait_for(lambda: focused_window() == other, 'restart lost tab keys')
            chord(0xffeb, 0xffe1, ord('2'))
            wait_for(lambda: all(prop(w, '_NET_WM_DESKTOP') == [1] for w in (second, third)),
                     'workspace move split a group')
            chord(0xffeb, ord('2'))
            wait_for(lambda: focused_window() == other and check_pair(), 'workspace lost selected tab')
            chord(0xffeb, 0xffe1, ord('1'))
            chord(0xffeb, ord('1'))
            wait_for(lambda: focused_window() == other and check_pair(), 'returning split tabs')
            chord(0xffeb, 0xffe1, ord('f'))
            left, top, width, height, _ = geometry(other)
            superdrag(left + width // 2, top + 10, 20, 15)
            moved = geometry(other)
            assert moved[:2] == (left + 20, top + 15), 'floating tab group did not move'
            chord(0xffeb, 0xffe1, 0xff51)
            wait_for(lambda: geometry(selected) == moved, 'switching moved a floating group')
            chord(0xffeb, 0xffe1, ord('t'))
            detach()
            wait_for(lambda: visible(second) and visible(third), 'detach lost a window')
            wait_for(lambda: set(prop(root, '_DWM_OVERVIEW_LIST')) == {second, third},
                     'overview missed detached tab')
            assert focused_window() == selected
            x.XSync(display, 1)
            chord(0xffe3, 0xff09)
            event = C.create_string_buffer(192)
            wait_for(lambda: x.XCheckTypedWindowEvent(display, selected, 2, event), 'tab keys stayed grabbed')
            group()
            wait_for(check_pair, 'could not regroup')
            fourth = window('added to existing group')
            wait_for(lambda: focused_window() == fourth, 'new window did not receive focus')
            group()
            windows = (second, third, fourth)
            wait_for(lambda: sum(map(visible, windows)) == 1, 'third tab did not join')
            chord(0xffe3, 0xffe1, ord('j'))
            chord(0xffe3, ord('3'))
            wait_for(lambda: focused_window() == other, 'reordering did not move the last tab left')
            chord(0xffe3, 0xffe1, ord('j'))
            chord(0xffe3, ord('1'))
            wait_for(lambda: focused_window() == selected, 'numbered tab shortcut failed')
            left, top, width, _, _ = geometry(selected)
            drag(left + width * 5 // 6, top - 15, 0, 0)
            wait_for(lambda: focused_window() == fourth, 'click did not select tab')
            drag(left + width * 5 // 6, top - 15, -2 * width // 3, 0)
            chord(0xffe3, ord('1'))
            wait_for(lambda: focused_window() == fourth, 'drag did not reorder tabs')
            chord(0xffeb, 0xffe3, ord('t'))
            left, top, width, _, _ = geometry(fourth)
            drag(left + width // 6, top - 15, 0, 100)
            wait_for(lambda: visible(fourth) and check_pair(), 'drag did not detach tab')
            target = second if visible(second) else third
            wait_for(lambda: geometry(target)[2] < width and geometry(fourth)[2] < width,
                     'detached tiles did not finish arranging')
            tx, ty, tw, _, _ = geometry(target)
            sx, sy, sw, _, _ = geometry(fourth)
            drag(sx + sw // 2, sy - 15, tx + tw // 2 - sx - sw // 2, ty - sy)
            wait_for(lambda: geometry(fourth)[2] == width and visible(fourth) and sum(map(visible, windows)) == 1,
                     'drag did not merge into existing tabs')
            left, top, width, _, _ = geometry(fourth)
            test.XTestFakeMotionEvent(display, 0, left + width * 5 // 6, top - 15, 0)
            test.XTestFakeButtonEvent(display, 3, True, 0)
            test.XTestFakeButtonEvent(display, 3, False, 0)
            x.XFlush(display)
            wait_for(menu_visible, 'tab action menu missing')
            chord(0xff0d)
            wait_for(lambda: visible(fourth) and check_pair(), 'detach broke remaining group')
            chord(0xffe9, 0xff09)
            wait_for(lambda: focused_window() in (second, third), 'could not focus remaining tabs')
            active = focused_window()
            remaining = third if active == second else second
            left, top, width, _, _ = geometry(active)
            test.XTestFakeMotionEvent(display, 0, left + width // 2, top - 15, 0)
            for button in (5, 4):
                test.XTestFakeButtonEvent(display, button, True, 0)
                test.XTestFakeButtonEvent(display, button, False, 0)
                x.XFlush(display)
                expected = remaining if button == 5 else active
                wait_for(lambda: focused_window() == expected, 'scroll did not switch tabs')
            chord(0xffe3, 0xffe1, ord('w'))

            def close_requested():
                event = C.create_string_buffer(192)
                if not x.XCheckTypedWindowEvent(display, active, 33, event):
                    return False
                request = C.cast(event, P(ClientMessage)).contents
                return request.data[0] == x.XInternAtom(display, b'WM_DELETE_WINDOW', 0)

            wait_for(close_requested, 'selected tab did not receive close request')
            x.XDestroyWindow(display, active)
            x.XFlush(display)
            wait_for(lambda: focused_window() == remaining and visible(remaining), 'next tab lost focus')
            assert geometry(remaining)[:3] == (left, top, width)
            assert prop(remaining, '_NET_FRAME_EXTENTS') == [1, 1, 33, 1]
            group()
            wait_for(lambda: not visible(fourth), 'could not group after close')
            left, top, width, _, _ = geometry(remaining)
            test.XTestFakeMotionEvent(display, 0, left + 3 * width // 4, top - 15, 0)
            active = fourth
            test.XTestFakeButtonEvent(display, 2, True, 0)
            test.XTestFakeButtonEvent(display, 2, False, 0)
            x.XFlush(display)
            wait_for(close_requested, 'middle click did not close the background tab')
            x.XDestroyWindow(display, fourth)
            x.XFlush(display)
            wait_for(lambda: prop(root, '_NET_CLIENT_LIST') == [remaining], 'stale tab after close')
            assert focused_window() == remaining
            assert wm.poll() is None, 'dwm crashed during grouping'
            print('x11 startup, typing, launcher, alt-tab, logout, native tabs, restart, close and detach: passed')
    finally:
        if display:
            x.XCloseDisplay(display)
        for process in (compositor, wm, server):
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        os.close(readfd)
        if writefd is not None:
            os.close(writefd)
        for name in ('dwm.log', 'xvfb.log'):
            path = temporary / name
            if path.exists() and path.stat().st_size:
                print(f'{name}:\n{path.read_text()[-4000:]}')
