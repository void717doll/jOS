#!/bin/sh
set -eu

root=$(CDPATH= cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work" PREFIX="$work/local" PATH="$work:$PATH"
unset DESTDIR
command -v gmake >/dev/null || ln -s "$(command -v make)" "$work/gmake"
printf '#!/bin/sh\necho OpenBSD\n' > "$work/uname"
printf '#!/bin/sh\necho "$*" >> "$HOME/packages"\n' > "$work/doas"
printf '#!/bin/sh\necho "$*"\n' > "$work/sndioctl"
printf '#!/bin/sh\necho 1000\n' > "$work/id"
chmod +x "$work/uname" "$work/doas" "$work/sndioctl" "$work/id"

DESTDIR="$work/stage" "$root/deploy.sh" >/dev/null
test -x "$work/stage$PREFIX/bin/dwm"
test -f "$work/stage$PREFIX/bin/dusk_menu.py"
test -f "$work/stage$PREFIX/bin/dwm_theme.py"
test ! -e "$HOME/.xsession"
test ! -e "$HOME/packages"
"$root/deploy.sh" >/dev/null
grep -q '^pkg_add gmake ' "$HOME/packages"
test -x "$HOME/.xsession"
grep -Fq "$PREFIX/bin/dwm-session" "$HOME/.xsession"
for name in dwm st dusk-menu dwm-launcher dwm-session dwm-status dwm-window-menu dwm-calendar; do
	test -x "$PREFIX/bin/$name"
done
test "$("$PREFIX/bin/dwm-action" volume-down-small)" = 'output.level=-0.01'
test "$("$PREFIX/bin/dwm-action" mic-mute)" = 'input.mute=!'
cat > "$work/apm" <<'EOF'
#!/bin/sh
case $1 in
-l) echo 101 ;;
-a) echo 1 ;;
esac
EOF
printf '#!/bin/sh\necho "$2" > "$HOME/status"\nexit 1\n' > "$work/xsetroot"
chmod +x "$work/apm" "$work/xsetroot"
"$PREFIX/bin/dwm-status" || test "$?" = 1
grep -q 'ac 100%' "$HOME/status"
echo custom > "$HOME/.xsession"
"$root/deploy.sh" --session >/dev/null
test "$(cat "$HOME/.xsession")" = custom
echo 'openbsd staging, session, battery and audio actions passed'
