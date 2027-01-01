#!/bin/sh
set -eu

root=$(CDPATH= cd "$(dirname "$0")/.." && pwd)
prefix=${PREFIX:-"$HOME/.local"}
bin=${DESTDIR:-}$prefix/bin
deps=false
session=false
if [ "$#" -eq 0 ] && [ -z "${DESTDIR:-}" ] && [ ! -x "$bin/dwm-session" ]; then
	deps=true
	session=true
fi
for option do
	case $option in
	setup) deps=true; session=true ;;
	--deps) deps=true ;;
	--session) session=true ;;
	--help|-h) echo 'usage: ./deploy.sh [setup] [--deps] [--session]'; exit ;;
	*) echo "unsupported openbsd option: $option" >&2; exit 1 ;;
	esac
done

case $prefix in
*[!a-zA-Z0-9_./-]*) echo 'PREFIX must not contain spaces or shell characters' >&2; exit 1 ;;
/*) ;;
*) echo 'PREFIX must be an absolute path' >&2; exit 1 ;;
esac

if [ -n "${DESTDIR:-}" ]; then
	if "$deps" || "$session"; then
		echo 'staging cannot change packages or login files' >&2
		exit 1
	fi
elif [ "$(id -u)" = 0 ]; then
	echo 'run as your desktop user' >&2
	exit 1
fi
if "$deps"; then
	doas pkg_add gmake wmctrl liberation-fonts dbus python3 py3-gobject3 gtk+3
fi

export PATH="/usr/local/bin:/usr/X11R6/bin:$PATH"
export CPPFLAGS="-D_BSD_SOURCE ${CPPFLAGS:-}"
for project in st dwm; do
	target=install
	# openbsd uses the system terminal database.
	[ "$project" != st ] || target=install-files
	gmake -C "$root/$project" "$target" PREFIX="$prefix" MANPREFIX="$prefix/man" \
		DESTDIR="${DESTDIR:-}" FREETYPEINC=/usr/X11R6/include/freetype2 RTLIB=
done
install -m 755 "$root"/openbsd/dwm-* "$root/dwm/scripts/dwm-themes" \
	"$root/dwm/scripts/dwm-window-menu" "$root/dwm/scripts/dwm-launcher" \
	"$root/dwm/scripts/dusk-menu" "$bin"
install -m 644 "$root/dwm/scripts/dusk_menu.py" "$root/dwm/scripts/dwm_theme.py" "$bin"
ln -sf dwm-action "$bin/dwm-calendar"
ln -sf dwm-action "$bin/dwm-battery"

if "$session"; then
	login=$HOME/.xsession
	if [ -L "$login" ] || [ -s "$login" ]; then
		echo "keeping $login. start jOS with exec \"$bin/dwm-session\""
	else
		printf "#!/bin/sh\nexec '%s/dwm-session'\n" "$bin" > "$login"
		chmod 755 "$login"
	fi
fi
