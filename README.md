# jOS

i mained kde. i didn’t want 75% of the features, but no other desktop felt
quite right. so i made dwm do the parts i missed.

why dwm? idk. lol.

jOS calls its dwm fork **dusk**. the executable and config paths still use `dwm`.

## what’s in it

- **overview** — hit the top-left hot corner, type to search, or click a workspace
  to filter. close windows straight from their previews. thumbnails stay frozen
  while videos keep playing. only the active tab appears in each group.
- **taskbar** — the active workspace and focused app are highlighted. apps share an icon and count
  per workspace. click to cycle or right-click for the group menu.
  scroll over the icons or click the page number to see more apps.
  hover for titles and up to four previews. click a preview to focus it or middle-click to close it.
- **tabs** — dusk groups windows from different apps in one frame. groups survive a dusk restart.
- **window swallowing** — on linux, a graphical child with a reported pid takes the focused, ungrouped st window’s place. close it to return to the shell.
- **titlebars in dusk** — drag floating windows by the titlebar, resize from the
  edges, or hide the titlebars. switch between cherry tiling and berry floating.
- **focus and restart** — keep typing when a new window opens. restart dusk
  without losing open apps, workspaces or window positions.
- **status bar** — wi-fi, bluetooth, weather, updates, battery history and power
  profiles. click the bell for grouped history. expand a message to copy, replay or dismiss it.
  middle-click for do not disturb.
  click the weather for a seven-day forecast or the clock for the calendar.
  use left/right to change months and `t` for today.
- **night light** — warms at sunset and clears at sunrise. defaults to oceanside, california.
  set `DWM_LOCATION=latitude:longitude` before starting the session to change it.
- **power saver** — kicks in at 20% on battery. plug in to restore the previous profile.
- **audio** — right-click volume to switch outputs. disconnecting the selected headphones pauses media in mpris players. do not disturb silences device alerts.
- **extras** — shared themes for dusk, st and menus, clipboard history,
  screenshots, recording, usb audio switching, automatic mounting and slock.

## install

on debian, ubuntu or arch, run these from the repo root as your regular user.

```sh
./deploy.sh
startx
```

jOS installs under `~/.local` and uses sudo for system changes. setup installs
dependencies, fonts and [capture tools](https://github.com/void717doll/bin),
fetches [wallpapers](https://github.com/dharmx/walls) and sets mpv as the
default for supported media and images. it leaves a nonempty `~/.xinitrc` alone.
with a custom one, run `startx "$HOME/.local/bin/dwm-session"` from a tty.

| command | action |
| --- | --- |
| `./deploy.sh` | install or update |
| `./deploy.sh setup` | repeat first-time setup |
| `./deploy.sh --session` | add jOS to the login screen |
| `./deploy.sh --media` | refresh file associations and dolphin’s app menu |
| `./deploy.sh --help` | show all options |

### openbsd

install the compiler and x11 sets, then run `./deploy.sh` as your desktop
user. setup uses `doas pkg_add`. log in through xenodm. if you already have
a custom `~/.xsession`, end it with `exec "$HOME/.local/bin/dwm-session"`.

the openbsd port includes dusk, st, the launcher, themes and the window list.
notifications, capture tools, media integration and automount
are linux-only.

## menus

`dusk-menu` reads one choice per line and prints the selection. for example,
`printf 'one\ntwo\n' | dusk-menu -i -p pick`. type to filter, move with the
arrow keys or ctrl+p/n, ctrl+backspace to delete the previous word, tab to
complete, enter to select and esc to cancel.

## keybinds

`super` is the windows key. see [config.def.h](dwm/config.def.h) for all bindings.

| keys | action |
| --- | --- |
| `super+enter` | open st |
| `super+t` | summon the floating st scratchpad here or hide it when focused |
| `super+space` | search apps with favorites first, or type `> command` to run a shell command |
| `super+f` | open dolphin |
| `super+v` | open clipboard history |
| `super+n` / `super+shift+n` | wi-fi / bluetooth audio |
| `super+shift+l` / `super+shift+w` | choose a theme / wallpaper |
| `super+shift+k` | pick and copy a color |
| `super+shift+y` / `super+shift+r` | take a screenshot / toggle recording |
| `super+l` | lock the screen |
| `super+ctrl+r` | restart dusk without closing apps |
| `super+shift+x` | log out |

### windows

| keys | action |
| --- | --- |
| `super+shift+t` / `super+shift+f` | tile / float windows |
| `super+ctrl+space` | toggle floating for the focused window |
| `super+shift+c` | center a floating window |
| `super+arrow` | swap neighboring tiles or snap a floating window to an edge |
| `super+alt+arrow` | focus a neighboring window |
| `super+page down` / `super+shift+page down` | minimize / restore |
| `super+shift+p` / `super+ctrl+b` | toggle titlebars / status bar |
| `alt+tab` / `alt+shift+tab` | switch windows forward / backward with frozen previews |
| `super+w`, `ctrl+f10` or top-left corner | open the overview |
| scroll or `page up` / `page down` | browse pages of up to 12 windows |
| type or press `ctrl+f` in the overview | filter by title, app or workspace. `esc` clears search |
| `ctrl+q`, middle-click or `×` in either view | close one window or confirm closing a group in the list |
| `super+1`–`5` | switch workspace |
| `super+shift+1`–`5` | move the focused window to a workspace |
| `super+shift+=` / `super+shift+-` | group windows into tabs / detach a tab |
| `ctrl+tab` / `ctrl+shift+tab` | next / previous tab |
| `ctrl+1`–`9`, `ctrl+0` | select tabs 1–10 |
| `ctrl+shift+j` / `ctrl+shift+k` | move the selected tab left / right |
| click / scroll on the titlebar | select a tab / cycle tabs |
| drag a tab along the bar / off the bar | reorder / detach |
| drag a tab or blank titlebar onto another titlebar | merge on the same monitor |
| `super` + left drag in a window | move the whole group |
| right-click a titlebar or tab | window actions, including detach for tabs |
| middle-click a tab | close |
| `ctrl+shift+w` | close the selected tab |
| `super+shift+q` | close the focused window |

## credits

[suckless](https://suckless.org/) and the patch authors behind dwm, st,
and slock. thanks to viliamkovac1223 for alttab, elbachir-one for
brightlight, jan christoph ebersbach and contributors for systray, and miles
alan for priority and bumbers. floating windows and frames come from joshua ervin’s
[berry](dwm/LICENSE.berry). palettes come from
[iterm2 color schemes](https://github.com/mbadolato/iTerm2-Color-Schemes/tree/master/windowsterminal),
[solarized](https://github.com/altercation/solarized/blob/master/xresources/solarized)
and [rosé pine](https://github.com/rose-pine/kitty/blob/main/dist/rose-pine.conf).

yeah i used ai, cry about it.
