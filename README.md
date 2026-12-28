# jOS

an x11 desktop built around dwm. switch between cherry tiling and berry
floating with `super+shift+t` and `super+shift+f`.

## install

from the repo root on debian, ubuntu, or arch, run as your regular user.
the installer uses sudo for system changes.

```sh
./deploy.sh
startx
```

the first run installs dependencies, fonts, and the screen locker. it writes
`~/.xinitrc` only if the file is missing or empty. with a custom `~/.xinitrc`,
start jOS from a tty with `startx "$HOME/.local/bin/dwm-session"`.

| command | purpose |
| --- | --- |
| `./deploy.sh` | install or update |
| `./deploy.sh setup` | repeat first-time setup |
| `./deploy.sh --session` | add jOS to the login screen |
| `./deploy.sh --media` | update mpv file associations and dolphin’s application menu |
| `./deploy.sh --help` | list install and staging options |

### what deploy changes on linux

- installs under `~/.local` unless you set `PREFIX`.
- clones or updates [bin](https://github.com/void717doll/bin) in `~/bin`
  and runs `sudo make install` for capture tools in `/usr/local/bin`.
- clones [walls](https://github.com/dharmx/walls) if `~/Pictures/walls` is missing.
- sets mpv as the default for supported audio, video, and image files in
  `~/.config/mimeapps.list`.
- installs a [wireplumber rule](dwm/60-jos-usb-audio.conf) that prefers usb
  audio outputs over built-in speakers. microphone selection stays unchanged.

### openbsd

install the compiler and x11 sets, then run `./deploy.sh` as your desktop
user. the first run uses `doas pkg_add` for gmake, wmctrl, liberation fonts
and dbus. log in through [xenodm](https://man.openbsd.org/xenodm).
if needed, enable it for the next boot with `doas rcctl enable xenodm`.

the installer creates `~/.xsession` when missing or empty. for a custom
session, end it with `exec "$HOME/.local/bin/dwm-session"`. use
`./deploy.sh --session` to repeat the login setup.

dwm, st, dmenu, tabbed, themes and the window menu are available.
[sndioctl](https://man.openbsd.org/sndioctl) handles audio keys,
xbacklight controls supported displays and [apm](https://man.openbsd.org/apm)
supplies battery status. `super+l` locks with xlock. [xidle](https://man.openbsd.org/xidle)
locks after ten minutes. `super+n` shows interface details.

linux-specific menus, notifications, capture tools, media integration and
automatic mounting are outside this port.

## shortcuts

`super` is the windows key. see [config.def.h](dwm/config.def.h) for all bindings.

| keys | action |
| --- | --- |
| `super+enter` | open st |
| `super+space` | launch an app with dmenu |
| `super+f` | open dolphin |
| `super+v` | open clipboard history |
| `super+n` / `super+shift+n` | wi-fi / bluetooth |
| `super+shift+l` / `super+shift+w` | choose a theme / wallpaper |
| `super+shift+k` | pick and copy a color |
| `super+shift+y` / `super+shift+r` | take a screenshot / toggle recording |
| `super+l` | lock the screen |
| `super+ctrl+r` | restart dwm without closing apps |
| `super+shift+x` | log out |

### windows

| keys | action |
| --- | --- |
| `super+shift+t` / `super+shift+f` | tile / float windows |
| `super+ctrl+space` | toggle floating for the focused window |
| `super+shift+c` | center a floating window |
| `super+arrow` | swap neighboring tiles or snap a floating window to an edge |
| `super+shift+p` / `super+ctrl+b` | toggle window titles / status bar |
| `alt+tab` / `alt+shift+tab` | switch windows forward / backward |
| `super+w`, `ctrl+f10` or top-left corner | show window snapshots across workspaces. click a window to switch |
| scroll or `page up` / `page down` | browse pages of up to 12 windows |
| type or press `ctrl+f` in the overview | filter by title, app or workspace. `esc` clears search |
| `ctrl+q`, middle-click or `×` in either view | close one window or confirm closing a group in the list |
| `super+1`–`9` | switch workspace |
| `super+shift+1`–`9` | move the focused window to a workspace |
| `super+shift+=` / `super+shift+-` | group windows in tabbed / detach a tab |
| `ctrl+tab` / `ctrl+shift+tab` | next / previous tab |
| `ctrl+shift+w` | close the selected tab |
| `super+shift+q` | close the focused window |

for one second after typing, new windows leave keyboard focus alone. dialogs
from the active window and explicit switches still work.

floating windows open centered and cascade when they would hide another window.
windows with the same app class group on each workspace. left-click to cycle,
right-click for close all. closing the focused window raises the next visible
window in its group.

click a workspace preview to filter windows. click it again to show all workspaces.
the overview freezes thumbnails until you reopen it. media keeps playing.
right-click anywhere in the overview to dismiss it.
without a compositor, the grouped window list opens instead.

weather and package checks start automatically. click the weather icon for the forecast or the arrow for updates.
click the bell for notification history. middle-click to toggle do not disturb.
clipboard history and nextcloud sync start at login.

## power

at 20% or below on battery, jOS switches to power saver. plugging in restores
the previous profile. automatic changes leave brightness alone.

click the battery to choose a profile. power saver sets brightness to 35%,
balanced to 60%, and performance to 85%. right-click for the last 24 hours
of battery readings. click the lightbulb to keep the screen awake.

## appearance

jOS loads `~/.Xresources` on login and falls back to `~/.Xdefaults`.
dwm, st, and dmenu share these defaults. use a program prefix for overrides.

```text
*.font: monospace:size=12
*.foreground: #cccccc
*.background: #222222
dmenu.selbackground: #666666
dwm.selbordercolor: #666666
dwm.titlebackground: #222222
```

run `xrdb -merge ~/.Xresources` to reload dwm colors. open new terminals and
menus to see changes there. restart dwm for font changes.

`dwm-themes` remembers your palette. choose `xresources` to use your own file.
palettes come from [iTerm2 Color Schemes](https://github.com/mbadolato/iTerm2-Color-Schemes/tree/master/windowsterminal),
[Solarized](https://github.com/altercation/solarized/blob/master/xresources/solarized),
and [Rosé Pine](https://github.com/rose-pine/kitty/blob/main/dist/rose-pine.conf).

## credits

- dwm, dmenu, st, tabbed, and slock: suckless and their contributors.
- berry floating movement and frames by joshua ervin ([license](dwm/LICENSE.berry)).
- dwm: alttab (viliamkovac1223), brightlight (elbachir-one), fancybar,
  colorfly, i3 master toggle, [fullgaps](https://dwm.suckless.org/patches/fullgaps/),
  and [systray](https://dwm.suckless.org/patches/systray/) (jan christoph
  ebersbach and contributors).
- dmenu: priority and bumbers by miles alan.
- st: xresources, alpha, anysize, blinking cursor, desktopentry, scrollback,
  autocomplete, clickurl, and drag-and-drop.
- slock: [auto-timeout](https://tools.suckless.org/slock/patches/auto-timeout/).
