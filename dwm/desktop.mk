PREFIX ?= $(HOME)/.local
DESTDIR ?=

HELPERS = action audio-notify background battery bluetooth calendar check launcher \
	media-inhibit mount network notifications session status themes updates \
	vpn wallpaper weather wifi window-menu

all:
	$(MAKE) -C ../slock
	$(MAKE) -C ../st
	$(MAKE)

install: all
	$(MAKE) -C ../slock install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	$(MAKE) -C ../st install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	$(MAKE) install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	install -m 644 scripts/dwm_panel.py scripts/menu-common.sh "$(DESTDIR)$(PREFIX)/bin/"
	install -m 755 $(addprefix scripts/dwm-,$(HELPERS)) scripts/col "$(DESTDIR)$(PREFIX)/bin/"
	install -m 755 scripts/lock "$(DESTDIR)$(PREFIX)/bin/dwm-lock"
	mkdir -p "$(DESTDIR)$(PREFIX)/share/dwm"
	install -m 644 dunstrc wallpaper picom.conf "$(DESTDIR)$(PREFIX)/share/dwm/"
	mkdir -p "$(DESTDIR)$(PREFIX)/share/xsessions"
	sed 's|@PREFIX@|$(PREFIX)|g' jos.desktop > "$(DESTDIR)$(PREFIX)/share/xsessions/jos.desktop"

clean:
	$(MAKE) -C ../slock clean
	$(MAKE) -C ../st clean
	$(MAKE) clean

.PHONY: all install clean
