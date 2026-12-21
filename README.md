# jOS

a small x11 desktop bundle. 

configs are bundled in `dwm/dunstrc` and `dwm/redshift.conf`.

click the battery to choose power saver, balanced, performance, or show usage.
switching profiles sets screen brightness to 35%, 60%, or 85%, respectively.
the battery icon turns orange in power saver.
the usage graph opens in `st`, and right-click opens it directly. it plots
charge changes and charging state over the last day of saved readings.
the wifi menu offers disconnect while connected.
click the lightbulb in the bar to toggle keep awake. the bulb turns yellow
and a notification appears when enabled. gray uses the normal idle rules.

## install

on a fresh debian, ubuntu, or arch install, log in at a tty and run:

```sh
./deploy.sh
startx
```

the first deploy installs dependencies including pipewire and wireplumber,
fonts, and the screen locker, and
creates `~/.xinitrc` to launch jOS, including when the file is empty. run
`./deploy.sh setup` to repeat setup. if you have a custom `~/.xinitrc`,
deploy keeps it and prints a direct
`startx` command for jOS:

```sh
startx "$HOME/.local/bin/dwm-session"
```

use `./deploy.sh --session` if you want jOS in an existing display manager's
session menu. install updates with `./deploy.sh`. the default prefix is `~/.local`; set
`PREFIX` to change it. deploy clones [bin](https://github.com/void717doll/bin)
into `~/bin` or updates the existing checkout, then runs `sudo make install`
to install capture helpers in `/usr/local/bin`.
deploy also clones [dharmx/walls](https://github.com/dharmx/walls) into
`~/Pictures/walls` if that path is absent.
deploy registers mpv for supported audio, video, and images in
`~/.config/mimeapps.list` (or `$XDG_CONFIG_HOME/mimeapps.list`).
run `./deploy.sh --media` to update just the media associations.
use `DESTDIR` to stage a package without installing the helpers. run
`./deploy.sh --help` for options.

## tools

- `col`: copies the color picked by [xcolor](https://github.com/Soft/xcolor)
  using `xclip`. first setup and `./deploy.sh --deps` install xcolor with cargo if
  it is missing. regular deploys skip the picker build.

- `dwm`: customized window manager with cherry, berry, the status bar, and
  desktop helpers.
- `dmenu`: application launcher.
- `st`: terminal.
- `tabbed`: grouped windows.
- `slock`: screen locker.

settings live in the source configs. user settings and session state go under
`~/.config/dwm` and `~/.local/state/dwm`.
jOS loads `~/.Xresources` on login, or `~/.Xdefaults` if it is missing.
st, dmenu, and dwm share the `font`, `foreground`, and `background` resources.
use a program prefix to override a shared setting, for example:

```text
*.font: monospace:size=12
*.foreground: #cccccc
*.background: #222222
dmenu.selbackground: #666666
dwm.selbordercolor: #666666
dwm.titlebackground: #222222
```

run `xrdb -merge ~/.Xresources` to reload colors in dwm and apply changes to
newly opened terminals and menus. dwm reads font changes when it starts.
dmenu flags such as `-fn` and `-sb` override resources for that invocation.

`dwm-themes` saves the chosen palette across logins. choose `xresources` to
return to your own file. the built-in palettes come from
[iTerm2 Color Schemes](https://github.com/mbadolato/iTerm2-Color-Schemes/tree/master/windowsterminal),
[Solarized](https://github.com/altercation/solarized/blob/master/xresources/solarized),
and [Rosé Pine](https://github.com/rose-pine/kitty/blob/main/dist/rose-pine.conf).

layout, title and bar visibility, and accent color are restored on login.
if wifi shows no networks, run `nmcli device status` to see whether
networkmanager sees and manages the adapter.

## keybinds

`super` is the windows key. `alt` is left alt.

| keys | action |
| --- | --- |
| `super` + `enter` | open terminal |
| `super` + `space` | open app launcher |
| `super` + `shift` + `t` | theme picker |
| `super` + `ctrl` + `shift` + `t` | cherry tiling |
| `super` + `shift` + `f` | berry floating |
| `super` + `shift` + `p` | show or hide window titles |
| `super` + `shift` + `c` | center the floating window |
| `super` + `shift` + `k` | pick and copy a color |
| `super` + `ctrl` + `space` | toggle floating for the focused window |
| `super` + arrow keys | snap the focused window to an edge |
| `alt` + `tab` / `shift` + `alt` + `tab` | switch visible windows |
| `super` + `w` / top-left screen corner | open the clickable dmenu window list |
| `super` + `shift` + `-` | detach the selected tab into its own window |
| `super` + `1`–`9` | switch workspace |
| `super` + `shift` + `1`–`9` | move window to workspace |
| `super` + `n` / `super` + `shift` + `n` | wifi / bluetooth menu |
| `super` + `l` | lock screen |
| `super` + `shift` + `y` | take a screenshot with `ss` |
| `super` + `shift` + `r` | start or stop recording with `rec` |

grouped windows use tabbed controls: `ctrl` + `tab` switches tabs,
`ctrl` + `shift` + `tab` switches backwards, and `ctrl` + `shift` + `w`
closes the selected tab. in floating mode, hold `super` and drag a tabbed window
to move the group.

dmenu results can be selected by hovering and clicking. the dwm bar leaves
window titles to tabbed for grouped windows, so the active tab title is not
shown twice. closing the last tab shuts down its container cleanly.

## credits

- dwm, dmenu, st, tabbed, and slock: suckless and their contributors.
- berry: joshua ervin; floating movement and frames. see `dwm/LICENSE.berry`.
- dwm: alttab (viliamkovac1223), brightlight (elbachir-one), fancybar,
  colorfly, i3 master toggle, [fullgaps](https://dwm.suckless.org/patches/fullgaps/),
  and [systray](https://dwm.suckless.org/patches/systray/) (jan christoph
  ebersbach and contributors).
- dmenu: priority and bumbers by miles alan.
- st: xresources, alpha, anysize, blinking cursor, desktopentry, scrollback,
  autocomplete, clickurl, and drag-and-drop.
- slock: [auto-timeout](https://tools.suckless.org/slock/patches/auto-timeout/).

changes are integrated into the tools; no patch files are bundled. licenses
stay beside each tool's source.
