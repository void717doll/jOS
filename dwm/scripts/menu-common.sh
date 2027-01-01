notify() {
	if command -v dunstify >/dev/null 2>&1; then
		timeout 2 dunstify -a dwm "$menu_name" "$*" || :
	fi
}

fail() {
	printf 'dwm: %s\n' "$*" >&2
	notify "$*"
	exit 1
}

terminal() {
	local program
	for program in st stterm xterm; do
		if command -v "$program" >/dev/null 2>&1; then
			exec "$program" -e "$@"
		fi
	done
	fail "$menu_name password prompts need st or xterm"
}
