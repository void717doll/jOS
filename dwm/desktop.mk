PREFIX ?= $(HOME)/.local
DESTDIR ?=

all:
	$(MAKE) -C ../slock
	$(MAKE) -C ../st
	$(MAKE) -C ../dmenu
	$(MAKE)

install: all
	$(MAKE) -C ../slock install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	$(MAKE) -C ../st install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	$(MAKE) -C ../dmenu install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	$(MAKE) install PREFIX="$(PREFIX)" DESTDIR="$(DESTDIR)"
	install -m 644 scripts/dusk_menu.py scripts/dwm_theme.py "$(DESTDIR)$(PREFIX)/bin/"
	install -m 755 scripts/dusk-menu scripts/dwm-action scripts/dwm-audio-notify scripts/dwm-session scripts/dwm-check scripts/dwm-background scripts/dwm-bluetooth scripts/dwm-calendar scripts/dwm-launcher scripts/dwm-notifications scripts/dwm-network scripts/dwm-status scripts/dwm-wallpaper scripts/dwm-weather scripts/dwm-wifi scripts/dwm-vpn scripts/dwm-mount scripts/dwm-window-menu scripts/dwm-media-inhibit "$(DESTDIR)$(PREFIX)/bin/"
	install -m 755 scripts/lock "$(DESTDIR)$(PREFIX)/bin/dwm-lock"
	install -m 755 scripts/col "$(DESTDIR)$(PREFIX)/bin/col"
	install -m 755 scripts/dwm-battery "$(DESTDIR)$(PREFIX)/bin/dwm-battery"
	install -m 755 scripts/dwm-updates "$(DESTDIR)$(PREFIX)/bin/dwm-updates"
	install -m 755 scripts/dwm-themes "$(DESTDIR)$(PREFIX)/bin/dwm-themes"
	mkdir -p "$(DESTDIR)$(PREFIX)/share/dwm"
	install -m 644 dunstrc wallpaper picom.conf "$(DESTDIR)$(PREFIX)/share/dwm/"
	mkdir -p "$(DESTDIR)$(PREFIX)/share/xsessions"
	sed 's|@PREFIX@|$(PREFIX)|g' jos.desktop > "$(DESTDIR)$(PREFIX)/share/xsessions/jos.desktop"

clean:
	$(MAKE) -C ../slock clean
	$(MAKE) -C ../st clean
	$(MAKE) -C ../dmenu clean
	$(MAKE) clean

.PHONY: all install clean
