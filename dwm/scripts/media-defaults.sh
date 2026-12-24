#!/bin/sh
set -eu

mpv_entry=/usr/share/applications/mpv.desktop
types=$(sed -n 's/^MimeType=//p' "$mpv_entry")
[ -n "$types" ] || exit 1
types=${types%;}
types="$types;image/jpeg;image/png;image/gif;image/webp;image/avif;image/bmp;image/tiff;image/apng;image/x-icon;image/vnd.microsoft.icon;image/x-portable-bitmap;image/x-portable-graymap;image/x-portable-pixmap;"

apps=${XDG_DATA_HOME:-"$HOME/.local/share"}/applications
mkdir -p "$apps"
entry=jos-mpv.desktop
temporary=$(mktemp "$apps/.jos-mpv.XXXXXX")
trap 'rm -f "$temporary"' EXIT
cat > "$temporary" <<EOF
[Desktop Entry]
Type=Application
Name=mpv
Icon=mpv
Exec=mpv --player-operation-mode=pseudo-gui --image-display-duration=inf -- %U
Terminal=false
Categories=AudioVideo;Player;
MimeType=$types
EOF
chmod 644 "$temporary"
mv -f "$temporary" "$apps/$entry"

config=${XDG_CONFIG_HOME:-"$HOME/.config"}
mkdir -p "$config"
python3 - "$config/mimeapps.list" "$entry" "$types" "${1:-}" <<'PY'
import configparser
import os
from pathlib import Path
import sys
import tempfile

# Dolphin needs an application menu to populate Open With under dwm.
menu = Path(sys.argv[1]).parent / 'menus/applications.menu'
dirs = (os.environ.get('XDG_CONFIG_DIRS') or '/etc/xdg').split(':')
if not any(Path(d, 'menus/applications.menu').is_file() for d in dirs if d):
    menu.parent.mkdir(parents=True, exist_ok=True)
    try:
        with menu.open('x') as output:
            output.write("""<Menu>
  <Name>Applications</Name>
  <DefaultAppDirs/>
  <DefaultDirectoryDirs/>
  <Include><All/></Include>
</Menu>
""")
    except FileExistsError:
        pass

path = Path(sys.argv[1]).resolve()
entry, types, mode = sys.argv[2:]
config = configparser.ConfigParser(interpolation=None, delimiters=('=',), strict=False)
config.optionxform = str
if path.exists():
    with path.open(encoding='utf-8') as existing:
        config.read_file(existing)
for name in ('Default Applications', 'Added Associations'):
    if name not in config:
        config.add_section(name)
defaults = config['Default Applications']
added = config['Added Associations']
removed = config['Removed Associations'] if 'Removed Associations' in config else {}

def associate(mime, default, *options):
    for section, apps in ((defaults, [default]), (added, [default, *options])):
        alternatives = [app for app in section.get(mime, '').split(';') if app and app not in apps]
        section[mime] = ';'.join(apps + alternatives) + ';'
    if mime in removed:
        alternatives = [app for app in removed[mime].split(';') if app and app not in (default, *options)]
        if alternatives:
            removed[mime] = ';'.join(alternatives) + ';'
        else:
            del removed[mime]

for mime in dict.fromkeys(types.strip(';').split(';')):
    associate(mime, entry)

if mode == '--with-editors':
    text_types = """
        text/plain text/markdown text/css text/html text/javascript text/typescript
        text/jsx text/tsx text/rust text/csv text/tab-separated-values text/tcl text/julia
        application/javascript application/typescript application/json application/json5
        application/xml application/yaml application/toml application/sql
        application/x-shellscript application/x-php application/x-perl application/x-ruby
        application/x-awk application/x-csh application/x-bat application/vnd.dart
    """.split()
    registry = Path('/usr/share/mime/types')
    if registry.is_file():
        text_types.extend(t for t in registry.read_text().splitlines()
                          if t.startswith('text/x-') and t != 'text/x-devicetree-binary')
    for mime in text_types:
        associate(mime, 'vim.desktop', 'code.desktop', 'codium.desktop')

with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as output:
    temporary = Path(output.name)
    try:
        config.write(output, space_around_delimiters=False)
        output.close()
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
PY
if command -v update-desktop-database >/dev/null 2>&1; then
	update-desktop-database "$apps" || :
fi
for builder in kbuildsycoca6 kbuildsycoca5; do
	if command -v "$builder" >/dev/null 2>&1; then
		timeout 10 "$builder" --noincremental || :
		break
	fi
done
printf 'mpv defaults saved in %s/mimeapps.list\n' "$config"
