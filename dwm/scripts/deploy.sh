#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_dir=$(CDPATH= cd -- "$script_dir/.." && pwd)
if [ "$(uname -s)" = OpenBSD ]; then
	exec "$source_dir/../openbsd/deploy.sh" "$@"
fi
prefix=${PREFIX:-"$HOME/.local"}
if [ "$#" -eq 1 ] && [ "$1" = --media ]; then
	if [ "$(id -u)" = 0 ] || [ -n "${DESTDIR:-}" ]; then
		printf 'jOS: run --media as your desktop user without DESTDIR\n' >&2
		exit 1
	fi
	if ! command -v mpv >/dev/null 2>&1; then
		. /etc/os-release
		case "$ID ${ID_LIKE:-}" in
		*debian*|*ubuntu*) sudo apt-get install -y mpv ;;
		*arch*) sudo pacman -S --needed mpv ;;
		*) printf 'jOS: install mpv with your package manager first\n' >&2; exit 1 ;;
		esac
	fi
	exec sh "$script_dir/media-defaults.sh"
fi
dependencies=false
session=false
locker=false
fonts=false
setup=false
if [ "$#" -eq 0 ] && [ -z "${DESTDIR:-}" ] && [ ! -x "$prefix/bin/dwm-session" ]; then
	setup=true
fi
while [ "$#" -gt 0 ]; do
	case "$1" in
	setup) setup=true ;;
	--deps) dependencies=true ;;
	--session) session=true ;;
	--lock) locker=true ;;
	--fonts) fonts=true ;;
	--help)
		printf 'usage: ./deploy.sh [--deps] [--session] [--lock] [--fonts]\n\n'
		printf '       ./deploy.sh setup\n'
		printf '       ./deploy.sh --media (make mpv the default media player)\n\n'
		printf 'build and install the jOS desktop bundle to PREFIX (default: ~/.local).\n'
		printf 'a fresh install with no arguments runs setup: dependencies, locker, fonts and ~/.xinitrc.\n'
		printf 'normal installs clone or update ~/bin and install its helpers using sudo.\n'
		printf 'wallpapers are cloned to ~/Pictures/walls if the path is absent.\n'
		printf '  --deps     install debian, ubuntu, or arch dependencies using sudo\n'
		printf '  --session  add jOS to the system x11 session menu using sudo\n'
		printf '  --fonts    download and install the ttf-all-the-icons font collection\n'
		printf '  --lock     enable the bundle screen locker using sudo\n'
		printf 'DESTDIR stages files; it cannot be combined with --deps, --session or --lock.\n'
		exit 0 ;;
	*) printf 'unknown option: %s\n' "$1" >&2; exit 1 ;;
	esac
	shift
done
if [ "$setup" = true ]; then
	dependencies=true
	locker=true
	fonts=true
fi
if [ -n "${DESTDIR:-}" ] && { [ "$dependencies" = true ] || [ "$session" = true ] || [ "$locker" = true ]; }; then
	printf 'jOS: staging cannot change system packages, login sessions or the screen locker\n' >&2
	exit 1
fi
if [ "$(id -u)" = 0 ]; then
	printf 'jOS: run as your desktop user; sudo is used only for system changes\n' >&2
	exit 1
fi
case "$prefix" in
/*) ;;
*) printf 'jOS: PREFIX must be an absolute path\n' >&2; exit 1 ;;
esac
case "$prefix" in
*[!a-zA-Z0-9_./-]*) printf 'jOS: PREFIX must not contain spaces or shell characters\n' >&2; exit 1 ;;
esac
for project in "$source_dir" "$source_dir/../dmenu" "$source_dir/../st" "$source_dir/../slock"; do
	[ -f "$project/Makefile" ] || { printf 'jOS: missing bundle component: %s\n' "$project" >&2; exit 1; }
done
PATH="$PATH:$prefix/bin:$HOME/.local/bin:${CARGO_HOME:-$HOME/.cargo}/bin"
export PATH
if [ "$dependencies" = true ]; then
	need_rust=false
	if ! command -v xcolor >/dev/null 2>&1 &&
		{ ! command -v cargo >/dev/null 2>&1 || ! command -v rustc >/dev/null 2>&1; }; then
		need_rust=true
	fi
	set --
	. /etc/os-release
	case "$ID ${ID_LIKE:-}" in
	*debian*|*ubuntu*)
		if [ "$need_rust" = true ]; then set -- cargo rustc; fi
		if [ "$(dpkg-query -W -f='${db:Status-Status}' libreoffice-core 2>/dev/null)" = installed ]; then
			set -- "$@" libreoffice-gtk3 dconf-cli
		fi
		sudo apt-get update
		sudo apt-get install -y "$@" git build-essential pkg-config ncurses-bin libx11-dev libxi-dev libxinerama-dev libxft-dev \
			libxcb1-dev libxcursor-dev \
			libxrandr-dev libxext-dev libcrypt-dev perl python3 python3-gi gir1.2-gtk-3.0 xdg-utils \
			libfontconfig1-dev libxrender-dev bash util-linux udev udisks2 libglib2.0-bin dbus-x11 dunst picom redshift xwallpaper \
			x11-utils x11-xserver-utils xinput xinit xauth xserver-xorg-core fonts-dejavu-core fontconfig \
			network-manager bluez lxpolkit iputils-ping \
			pipewire pipewire-pulse pipewire-alsa libspa-0.2-bluetooth wireplumber power-profiles-daemon \
			pulseaudio-utils sound-theme-freedesktop brightnessctl copyq xss-lock flameshot ffmpeg slop xclip wmctrl curl unicode-data \
			vim dolphin qt5-gtk-platformtheme qt6-gtk-platformtheme kde-style-breeze xdg-desktop-portal-gtk gimp mpv mpv-mpris nextcloud-desktop gnome-keyring libpam-gnome-keyring
		;;
	*arch*)
		if [ "$need_rust" = true ]; then set -- rust; fi
		sudo pacman -S --needed --noconfirm "$@" git base-devel pkgconf pacman-contrib ncurses libx11 libxi libxinerama libxft libxrandr libxext \
			libxcb libxcursor \
			libxrender libxcrypt fontconfig freetype2 perl python python-gobject gtk3 xdg-utils bash util-linux systemd udisks2 glib2 dbus \
			dunst picom redshift xwallpaper xorg-xrandr xorg-xsetroot xorg-xset xorg-xinput xorg-xinit xorg-xauth xorg-xrdb xorg-server \
			ttf-dejavu networkmanager bluez polkit lxsession iputils libpulse sound-theme-freedesktop brightnessctl copyq xss-lock flameshot \
			pipewire pipewire-pulse pipewire-alsa wireplumber power-profiles-daemon python-gobject \
			ffmpeg slop xclip wmctrl curl unicode-character-database vim dolphin breeze xdg-desktop-portal-gtk \
			gimp mpv nextcloud-client gnome-keyring
		;;
	*) printf 'jOS: --deps supports debian, ubuntu, and arch\n' >&2; exit 1 ;;
	esac
	if command -v systemctl >/dev/null 2>&1; then
		sudo systemctl enable --now NetworkManager.service
		sudo systemctl enable --now bluetooth.service
	fi
elif [ -z "${DESTDIR:-}" ] && ! command -v powerprofilesctl >/dev/null 2>&1; then
	. /etc/os-release
	case "$ID ${ID_LIKE:-}" in
	*debian*|*ubuntu*) sudo apt-get install -y power-profiles-daemon ;;
	*arch*) sudo pacman -S --needed power-profiles-daemon python-gobject ;;
	esac
fi
make -C "$source_dir" -f desktop.mk install PREFIX="$prefix" DESTDIR="${DESTDIR:-}"
if [ -z "${DESTDIR:-}" ] && [ -r /usr/share/applications/mpv.desktop ]; then
	if command -v vim >/dev/null 2>&1; then
		sh "$script_dir/media-defaults.sh" --with-editors
	else
		sh "$script_dir/media-defaults.sh"
	fi
fi
if [ -z "${DESTDIR:-}" ] && command -v libreoffice >/dev/null && command -v dconf >/dev/null; then
	# let the page follow the desktop theme unless the user chose a background.
	background=/org/libreoffice/registry/org.openoffice.Office.Common/Appearance/UseOnlyWhiteDocBackground
	if [ -z "$(dconf read "$background")" ]; then
		dconf write "$background" false || printf 'could not set libreoffice page background\n' >&2
	fi
fi
if [ "$locker" = true ]; then
	sudo install -o root -g root -m 4755 "$source_dir/../slock/slock" /usr/local/bin/dwm-slock
fi
if [ "$session" = true ]; then
	for name in dwm dwm-local jwm jwm-local jvm jvm-local; do
		rm -f "$prefix/share/xsessions/$name.desktop"
	done
	sudo rm -f /usr/share/xsessions/dwm.desktop /usr/share/xsessions/dwm-local.desktop \
		/usr/share/xsessions/jwm.desktop /usr/share/xsessions/jwm-local.desktop \
		/usr/share/xsessions/jvm.desktop /usr/share/xsessions/jvm-local.desktop
	sudo install -Dm644 "$prefix/share/xsessions/jos.desktop" /usr/share/xsessions/jos.desktop
fi
if [ -z "${DESTDIR:-}" ]; then
	wireplumber=${XDG_CONFIG_HOME:-"$HOME/.config"}/wireplumber/wireplumber.conf.d
	install -Dm644 "$source_dir/60-jos-usb-audio.conf" "$wireplumber/60-jos-usb-audio.conf"
	xinitrc=$HOME/.xinitrc
	if [ ! -L "$xinitrc" ] && { [ ! -e "$xinitrc" ] || { [ -f "$xinitrc" ] && [ ! -s "$xinitrc" ]; }; }; then
		temporary=$(mktemp "$xinitrc.XXXXXX")
		printf '#!/bin/sh\nexport XDG_SESSION_TYPE=x11\nexec "%s/bin/dwm-session"\n' "$prefix" > "$temporary"
		chmod 755 "$temporary"
		mv -fT "$temporary" "$xinitrc"
		printf '\nrun startx from a tty to launch jOS.\n'
	elif [ "$setup" = true ]; then
		printf '\n%s already exists. to launch jOS from a tty:\n  startx "%s/bin/dwm-session"\n' "$xinitrc" "$prefix"
	fi
fi
if [ -z "${DESTDIR:-}" ]; then
	bin_repo=https://github.com/void717doll/bin
	bin_checkout=$HOME/bin
	if [ -e "$bin_checkout" ] || [ -L "$bin_checkout" ]; then
		origin=
		if [ -e "$bin_checkout/.git" ]; then
			origin=$(git -C "$bin_checkout" config --local --get remote.origin.url) || origin=
		fi
		case "$origin" in
		"$bin_repo"|"$bin_repo.git"|git:void717doll/bin.git|git@github.com:void717doll/bin.git)
			git -C "$bin_checkout" pull --ff-only
			;;
		*) printf 'jOS: %s already exists and is not a checkout of %s\n' "$bin_checkout" "$bin_repo" >&2; exit 1 ;;
		esac
	else
		git clone --depth 1 "$bin_repo" "$bin_checkout"
	fi
	bin_stage=$(mktemp -d)
	trap 'rm -rf -- "$bin_stage"' EXIT
	trap 'exit 1' HUP INT TERM
	git -C "$bin_checkout" archive --format=tar -o "$bin_stage/bin.tar" HEAD
	tar -xf "$bin_stage/bin.tar" -C "$bin_stage"
	(
		cd "$bin_stage"
		# older ss versions pass gui options to the config subcommand.
		sed -i 's/^flameshot config --showgelp false  gui /flameshot gui /' ss
		sudo make install
	)
	pictures=$HOME/Pictures
	mkdir -p "$pictures"
	if [ ! -e "$pictures/walls" ] && [ ! -L "$pictures/walls" ]; then
		git clone --depth 1 https://github.com/dharmx/walls "$pictures/walls"
	fi
fi
if [ "$fonts" = true ]; then
	PREFIX="$prefix" DESTDIR="${DESTDIR:-}" "$script_dir/install-fonts.sh"
fi
if [ "$dependencies" = true ] && ! command -v xcolor >/dev/null 2>&1; then
	if command -v cargo >/dev/null 2>&1; then
		cargo install xcolor --locked --root "$prefix" ||
			printf 'jOS: cargo could not install xcolor.\n' >&2
	else
		printf 'jOS: installing xcolor needs a working cargo.\n' >&2
	fi
fi
printf '\njOS installed to %s%s\n' "${DESTDIR:-}" "$prefix"
if [ -z "${DESTDIR:-}" ]; then
	"$prefix/bin/dwm-check" || :
	if [ "$session" = true ]; then
		printf '\nlog out and select jOS in the x11 session menu.\n'
	fi
fi
