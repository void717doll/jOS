#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import date, timedelta

project = Path(__file__).resolve().parents[1]


def script(path, body):
    path.write_text('#!/bin/sh\nset -eu\n' + body)
    path.chmod(0o755)


with tempfile.TemporaryDirectory(prefix='dwm-helpers-') as directory:
    root = Path(directory)
    bindir = root / 'bin'
    bindir.mkdir()
    trace = root / 'trace'
    env = dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root / 'config'),
               PATH=f'{bindir}:/usr/bin:/bin', TRACE=str(trace), DWM_WALLPAPER='/missing-wallpaper',
               DWM_WALLS_DIR=str(root / 'Pictures/walls'))
    script(bindir / 'nmcli', r'''
[ "${FAILED:-no}" = no ] || exit 1
case "$*" in
*device\ status) printf 'wlan0:wifi:%s\n' "${STATE:-connected}";;
*connection\ show\ --active) [ "${VPN:-no}" = yes ] && printf 'vpn:11111111-1111-1111-1111-111111111111\n';;
*-g\ vpn.service-type\ connection\ show\ uuid*) [ "${VPN:-no}" = yes ] && printf '%s\n' "${VPN_SERVICE:-org.freedesktop.NetworkManager.openvpn}";;
*device\ wifi\ list*) printf "yes:%s\n" "${SIGNAL-75}";;
*device\ show*) printf '192.0.2.1\n';;
esac
''')
    script(bindir / 'ping', '''
printf '%s\n' "$*" > "$TRACE"
[ "${UNREACHABLE:-no}" = no ] || exit 1
printf '64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=43.1 ms\n'
''')

    wireless = root / 'wireless'
    wireless.write_text('')
    wifi_script = bindir / 'dwm-wifi'
    wifi_script.write_text((project / 'scripts' / 'dwm-wifi').read_text().replace('/proc/net/wireless', str(wireless)))
    wifi_script.chmod(0o755)

    def wifi(*args, **values):
        return subprocess.check_output([wifi_script, *args],
                                       env=dict(env, **values), text=True).strip()

    assert wifi() == ' 43ms'
    assert '-I wlan0 192.0.2.1' in trace.read_text()
    assert wifi('--color') == '\x07\x04\x14\x05 43ms\x08\x01'
    assert wifi(VPN='yes') == ' 43ms'
    assert wifi('--color', VPN='yes') == '\x07\x04\x05 43ms\x08\x01'
    assert wifi(VPN='yes', VPN_SERVICE='org.freedesktop.NetworkManager.openconnect') == ' 43ms'
    assert wifi(UNREACHABLE='yes') == ' n/a'
    assert wifi('--color', UNREACHABLE='yes') == '\x07\x04\x14\x05 n/a\x08\x01'
    trace.write_text('')
    assert wifi(STATE='disconnected') == ''
    assert wifi(FAILED='yes') == ''
    assert wifi('--color', STATE='disconnected') == '\x07\x05\x05\x08\x01'
    assert wifi('--color', FAILED='yes') == '\x07\x05\x05\x08\x01'
    assert not trace.read_text(), 'disconnected wifi sent a ping'

    for signal, level in ((0, 1), (19, 1), (20, 2), (39, 2), (40, 3), (59, 3), (60, 4), (79, 4), (80, 5), (100, 5)):
        result = wifi('--color', SIGNAL=str(signal))
        color = chr(3 if signal <= 10 else 2 if signal <= 25 else 6 if signal <= 50 else 4)
        assert result == f'\x07{color}{chr(16 + level)}\x05 43ms\x08\x01'
    for signal in ('', '--', '-1', '101', 'bad'):
        assert wifi('--color', SIGNAL=signal) == '\x07\x05\x05 43ms\x08\x01'

    for signal, color in ((10, 3), (11, 2), (25, 2), (26, 6), (50, 6), (51, 4)):
        assert wifi('--color', SIGNAL=str(signal)).startswith(f'\x07{chr(color)}')
    wireless.write_text('wlan0: 0000 35. -60. -256 0 0 0 0 0 0\n')
    assert wifi(SIGNAL='') == ' 43ms'
    assert wifi('--color', SIGNAL='') == '\x07\x06\x13\x05 43ms\x08\x01'
    script(bindir / 'curl', "printf '%s\\n' \"$@\" > \"$TRACE.curl\"\n" +
           '[ "${WEATHER_FAIL:-no}" = no ] || exit 28\n' +
           'case "$*" in *open-meteo*) printf "%s" "$FORECAST_RESPONSE" ;; ' +
           '*) printf "%s" "$WEATHER_RESPONSE" ;; esac\n')

    def weather(response, **values):
        return subprocess.check_output([project / 'scripts' / 'dwm-weather'],
                                       env=dict(env, WEATHER_RESPONSE=response, **values), text=True).strip()

    for condition, icon in (('Sunny', ''), ('Clear', ''), ('Partly cloudy', ''),
                            ('Light rain', ''), ('Light drizzle', ''), ('Snow', ''),
                            ('Mist', ''), ('Thunderstorm', '')):
        assert weather('+72°F|' + condition) == f'{icon} +72°F {condition.lower()}'
    curl_args = Path(str(trace) + '.curl').read_text().splitlines()
    assert 'https://wttr.in/Oceanside?u&lang=en' in curl_args
    assert 'format=%t|%C' in curl_args
    assert curl_args[curl_args.index('--max-time') + 1] == '4'
    assert weather('-5°F|Snow') == ' -5°F snow'
    for response in ('', '<html>error</html>', 'oops|Sunny', '+72°F|bad\x03colour',
                     '+72°F|Sunny\nerror', '+72°F|' + 'a' * 100):
        assert weather(response) == ' n/a'
    assert weather('+72°F|Sunny', WEATHER_FAIL='yes') == ' n/a'
    script(bindir / 'st', 'printf "%s\\n" "$@" > "$TRACE.st"\n')
    subprocess.run([project / 'scripts' / 'dwm-weather', '--forecast'], env=dict(env, DWM_KEEP_AWAKE=str(root / 'awake')), check=True)
    assert (root / 'awake.weather').exists()
    assert Path(str(trace) + '.st').read_text().splitlines() == [
        '-c', 'dwm-weather', '-t', 'weather', '-g', '54x20', '-e',
        sys.executable, str(project / 'scripts' / 'dwm-weather'), '--show-forecast']
    forecast_dates = [(date.today() + timedelta(days=offset)).isoformat() for offset in range(7)]
    forecast = {
        'current': {'temperature_2m': 72, 'relative_humidity_2m': 55,
                    'apparent_temperature': 73, 'weather_code': 0, 'wind_speed_10m': 5},
        'daily': {'time': forecast_dates, 'weather_code': [0, 63, 2, 3, 45, 71, 95],
                  'temperature_2m_max': [80, 75, 77, 72, 69, 61, 66],
                  'temperature_2m_min': [60, 58, 59, 56, 53, 48, 51],
                  'precipitation_probability_max': [0, 40, 10, 20, 0, 10, 80]},
    }
    result = subprocess.run([project / 'scripts' / 'dwm-weather', '--show-forecast'],
                            env=dict(env, FORECAST_RESPONSE=json.dumps(forecast)), input='\n',
                            capture_output=True, text=True, check=True)
    assert 'now: clear, 72°f (feels like 73°f)' in result.stdout
    assert '7-day forecast' in result.stdout and 'today      clear' in result.stdout
    assert 'press enter to close\n' in result.stdout
    result = subprocess.run([project / 'scripts' / 'dwm-weather', '--show-forecast'],
                            env=dict(env, WEATHER_FAIL='yes'), input='\n',
                            capture_output=True, text=True, check=True)
    assert result.stdout == 'could not load forecast\n\npress enter to close\n'

    script(bindir / 'st', 'printf "%s\\n" "$@" > "$TRACE"\n')
    subprocess.run([project / 'scripts' / 'dwm-calendar'], env=env, check=True)
    assert trace.read_text().splitlines() == ['-c', 'dwm-calendar', '-t', 'calendar',
                                            '-g', '36x22', '-e', str(project / 'scripts' / 'dwm-calendar'), '--show']
    calendar = subprocess.run([project / 'scripts' / 'dwm-calendar', '--show'], input='\n',
                              capture_output=True, text=True, check=True)
    weekdays = calendar.stdout.splitlines()[3]
    assert all(day in weekdays for day in ('su', 'mo', 'tu', 'we', 'th', 'fr', 'sa'))
    assert 'us federal holidays' in calendar.stdout
    assert 'left/right: previous/next month' in calendar.stdout and 'q: close' in calendar.stdout
    fixed_calendar = bindir / 'calendar-fixed-date'
    fixed_calendar.write_text((project / 'scripts' / 'dwm-calendar').read_text().replace(
        'today = date.today()', 'today = date(2026, 10, 1)').replace(
        'month = date.today().replace(day=1)', 'month = date(2026, 10, 1)'))
    fixed_calendar.chmod(0o755)
    fixed = subprocess.run([fixed_calendar, '--show'], input='\n', capture_output=True,
                           text=True, check=True).stdout.splitlines()
    holiday_start = fixed.index('us federal holidays')
    assert any('columbus day' in line for line in fixed[holiday_start:])

    wallpapers = root / 'Pictures/walls'
    (wallpapers / 'flowers').mkdir(parents=True)
    for name in ('flowers/red flower.jpg', 'blue.PNG', 'not an image.txt', 'line\nbreak.png'):
        (wallpapers / name).touch()
    script(bindir / 'dmenu', '''
case "$*" in
*'wallpaper directory:'*) cat > "$TRACE.menu-dirs"; choice=${DIR_CHOICE:-${CHOICE:-}};;
*'wallpaper:'*) cat > "$TRACE.menu-files"; choice=${FILE_CHOICE:-${CHOICE:-}};;
*) cat > "$TRACE.menu-other"; choice=${CHOICE:-};;
esac
printf '%s\n' "$choice"
exit "${CANCEL:-0}"
''')
    script(bindir / 'xwallpaper', '[ "${FAILED:-no}" = no ] || exit 1\nprintf "%s\n" "$@" > "$TRACE"\n')
    script(bindir / 'xsetroot', 'printf "%s\\n" "$@" > "$TRACE"\n')
    script(bindir / 'dunstify', '[ "${NOTICE_FAIL:-no}" = no ] || exit 1\nprintf "%s\\n" "$@" > "$TRACE.notice"\n')

    def choose_wallpaper(directory, filename, check=True, **values):
        return subprocess.run([project / 'scripts' / 'dwm-wallpaper'],
                              env=dict(env, DIR_CHOICE=directory, FILE_CHOICE=filename, **values),
                              check=check)

    selected = 'flowers/red flower.jpg'
    choose_wallpaper('walls/flowers/', 'red flower.jpg')
    assert trace.read_text().splitlines() == ['--zoom', str(wallpapers / selected)]
    assert Path(str(trace) + '.menu-dirs').read_text().splitlines() == [
        '[random directory + wallpaper]', 'walls/', 'walls/flowers/']
    assert Path(str(trace) + '.menu-files').read_text().splitlines() == [
        '[random wallpaper]', 'red flower.jpg']
    saved = root / 'config/dwm/wallpaper'
    assert saved.read_text() == f'{wallpapers / selected}\n'
    history = root / 'config/dwm/wallpaper.previous'
    notice = Path(str(trace) + '.notice')
    assert history.read_text() == '\n'
    assert 'wallpaper changed (red flower.jpg)' in notice.read_text()
    assert 'undo' not in notice.read_text().lower()
    for choice, cancel in (('', '1'), ('../outside.jpg', '0'), ('arbitrary text', '0')):
        trace.write_text('')
        notice.write_text('')
        subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE=choice, CANCEL=cancel), check=True)
        assert not notice.read_text()
        assert not trace.read_text() and saved.read_text() == f'{wallpapers / selected}\n'
    result = choose_wallpaper('walls/', 'blue.PNG', check=False, FAILED='yes')
    assert result.returncode != 0 and saved.read_text() == f'{wallpapers / selected}\n'


    assert not notice.read_text(), 'failed apply sent a success notification'
    assert history.read_text() == '\n'
    choose_wallpaper('walls/', 'blue.PNG')
    assert history.read_text() == f'{wallpapers / selected}\n'
    assert Path(str(trace) + '.menu-dirs').read_text().splitlines()[0] == '[undo last change]'
    subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[undo last change]'), check=True)
    assert saved.read_text() == f'{wallpapers / selected}\n'
    assert trace.read_text().splitlines() == ['--zoom', str(wallpapers / selected)]
    assert not history.exists()
    assert 'wallpaper restored' in notice.read_text()

    # returning to the original solid background is also undoable.
    saved.write_text('\n')
    choose_wallpaper('walls/', 'blue.PNG', NOTICE_FAIL='yes')
    assert saved.read_text() == f'{wallpapers / "blue.PNG"}\n'
    subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[undo last change]'), check=True)
    assert trace.read_text().splitlines() == ['-solid', '#222222']
    assert saved.read_text() == '\n' and not history.exists()

    choose_wallpaper('walls/flowers/', 'red flower.jpg')
    choose_wallpaper('walls/', 'blue.PNG')
    choose_wallpaper('walls/', 'blue.PNG')
    assert history.read_text() == f'{wallpapers / selected}\n', 'same selection erased undo'
    subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[random directory + wallpaper]'), check=True)
    assert saved.read_text() == f'{wallpapers / selected}\n', 'random repeated the current image'
    assert history.read_text() == f'{wallpapers / "blue.PNG"}\n'
    subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[undo last change]'), check=True)
    assert saved.read_text() == f'{wallpapers / "blue.PNG"}\n'
    choose_wallpaper('walls/flowers/', 'red flower.jpg')
    choose_wallpaper('walls/', 'blue.PNG')
    (wallpapers / selected).unlink()
    result = subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[undo last change]'), capture_output=True)
    assert result.returncode != 0
    assert history.read_text() == f'{wallpapers / selected}\n'
    assert saved.read_text() == f'{wallpapers / "blue.PNG"}\n'

    trace.write_text('')
    subprocess.run([project / 'scripts' / 'dwm-wallpaper'], env=dict(env, CHOICE='[random directory + wallpaper]'), check=True)
    assert not trace.read_text(), 'single-image random selection reapplied the current image'

    resources = root / '.Xresources'
    resources.write_text('*.font: monospace:size=12\nst.background: #121212\n')
    database = root / 'database'
    database.write_text(resources.read_text() + 'Xft.dpi: 96\n')
    script(bindir / 'dmenu', 'cat > "$TRACE.themes"\n[ -n "$CHOICE" ]\nprintf "%s\\n" "$CHOICE"\n')
    script(bindir / 'xrdb', r'''
case "$*" in
*'-query') cat "$DATABASE" ;;
*'-load '*) for file do :; done; cp "$file" "$DATABASE" ;;
*'-merge '*)
    for file do :; done
    awk -F: '{ values[$1] = $0 } END { for (key in values) print values[key] }' \
        "$DATABASE" "$file" > "$DATABASE.new"
    mv "$DATABASE.new" "$DATABASE" ;;
esac
''')
    theme = project / 'scripts/dwm-themes'
    theme_env = dict(env, DATABASE=str(database), DISPLAY=':99', XDG_STATE_HOME=str(root / 'state'),
                     DWM_KEEP_AWAKE='', XDG_RUNTIME_DIR=str(root))
    overlay = root / 'state/dwm/theme.Xresources'
    subprocess.run([theme], env=dict(theme_env, CHOICE=''), check=True)
    entries = Path(f'{trace}.themes').read_text().splitlines()
    assert len(entries) == len(set(entries)) == 15
    assert entries[0] == 'xresources'
    assert {'gruvbox light', 'catppuccin latte', 'tokyonight day', 'one half light',
            'tomorrow', 'material', 'color nostalgia', 'white on black'}.isdisjoint(entries)
    assert not overlay.exists()
    overlay.write_text('st.background: #d9d5ba\ndwm.background: #d9d5ba\n')
    original_database = database.read_text()
    subprocess.run([theme, '--load'], env=theme_env, check=True)
    assert database.read_text() == original_database
    for choice in entries[1:]:
        subprocess.run([theme], env=dict(theme_env, CHOICE=choice), check=True)
        colors = overlay.read_text().splitlines()
        assert len([line for line in colors if line.startswith('st.color')]) == 16
        assert all(len(line.rsplit('#', 1)[-1]) == 6 for line in colors)
        if choice == 'dracula':
            assert 'st.color9: #ff6e6e' in colors
    subprocess.run([theme], env=dict(theme_env, CHOICE='dracula'), check=True)
    database.write_text(resources.read_text() + 'Xft.dpi: 108\n')
    (root / 'dwm-theme-baseline-:99').unlink()
    subprocess.run([theme, '--load'], env=theme_env, check=True)
    assert 'dwm.background: #282a36' in database.read_text()
    assert 'st.color9: #ff6e6e' in database.read_text()
    with database.open('a') as db:
        db.write('Xcursor.size: 24\n')
    subprocess.run([theme], env=dict(theme_env, CHOICE='xresources'), check=True)
    assert not overlay.exists()
    assert set(database.read_text().splitlines()) == {
        '*.font: monospace:size=12', 'st.background: #121212', 'Xft.dpi: 108', 'Xcursor.size: 24',
    }
    assert resources.read_text() == '*.font: monospace:size=12\nst.background: #121212\n'

    script(bindir / 'wmctrl', r"""
case "$*" in
'-l -x -G')
    printf '%s\n' '0x01 0 10 20 710 759 dolphin.dolphin host site — Dolphin' \
        '0x02 0 30 40 820 760 dolphin.dolphin host site — Dolphin' \
        '0x03 1 -500 20 710 759 dolphin.dolphin host site — Dolphin' \
        '0x04 -1 10 20 400 300 app.App host pinned' ;;
*) printf '%s\n' "$*" > "$TRACE" ;;
esac
""")
    script(bindir / 'xprop', 'exit 0\n')
    script(bindir / 'dmenu', r"""
if [ "$5" = 2 ]; then
    cat > "$TRACE.confirm"
    printf '%s\n' "$CONFIRM"
elif [ "$7" = window ]; then
    cat > "$TRACE.window-menu"
    printf '%s\n' "$CHOICE"
    exit "${ACTION:-0}"
else
    cat > "$TRACE.group"
    [ -n "${MEMBER:-}" ] || exit 1
    printf '%s\n' "$MEMBER"
    exit "${MEMBER_ACTION:-0}"
fi
""")
    script(bindir / 'dwm', 'echo "$*" > "$TRACE"')
    menu = project / 'scripts/dwm-window-menu'
    group = '(2) workspace 1: site — Dolphin'
    subprocess.run([menu], env=dict(env, CHOICE=group, MEMBER='2. 820x760 at 30, 40'), check=True)
    assert Path(f'{trace}.window-menu').read_text().splitlines() == [
        group, 'workspace 2: site — Dolphin', 'all workspaces: pinned',
    ]
    assert Path(f'{trace}.group').read_text().splitlines() == [
        '1. 710x759 at 10, 20', '2. 820x760 at 30, 40',
    ]
    assert trace.read_text().strip() == '-i -a 0x02'
    subprocess.run([menu], env=dict(env, CHOICE='workspace 2: site — Dolphin'), check=True)
    assert trace.read_text().strip() == '-i -a 0x03'
    trace.unlink()
    subprocess.run([menu], env=dict(env, CHOICE=group), check=True)
    assert not trace.exists()
    subprocess.run([menu], env=dict(env, CHOICE=group, ACTION='2', CONFIRM='cancel'), check=True)
    assert not trace.exists()
    subprocess.run([menu], env=dict(env, CHOICE=group, ACTION='2', CONFIRM='close all ' + group), check=True)
    assert trace.read_text().strip() == '-close 0x01 0x02'
    subprocess.run([menu], env=dict(env, CHOICE=group, MEMBER='2. 820x760 at 30, 40',
                                    MEMBER_ACTION='2'), check=True)
    assert trace.read_text().strip() == '-close 0x02'

print('wifi, wallpapers, themes, and window menu selection: passed (commands mocked)')
