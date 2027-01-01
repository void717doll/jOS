#!/usr/bin/env python3
import os
import re
from pathlib import Path
import subprocess
import json
import time
import tempfile
import shutil

project = Path(__file__).resolve().parents[1]


def check_clock(bar):
    assert re.search(r'\x16\d\d:\d\d [ap]m\x17', bar)


def script(path, body):
    path.write_text('#!/bin/sh\nset -eu\n' + body)
    path.chmod(0o755)


with tempfile.TemporaryDirectory(prefix='dwm-status-') as directory:
    root = Path(directory)
    bindir = root / 'bin'
    bindir.mkdir()
    (bindir / 'menu-common.sh').symlink_to(project / 'scripts/menu-common.sh')
    mains = root / 'power/AC'
    mains.mkdir(parents=True)
    (mains / 'type').write_text('Mains\n')
    (mains / 'online').write_text('0\n')
    battery = root / 'power/BAT0'
    battery.mkdir(parents=True)
    for name, value in {'type': 'Battery', 'present': '1', 'capacity': '73',
                        'status': 'Discharging'}.items():
        (battery / name).write_text(value + '\n')
    status = bindir / 'dwm-status'
    status.write_text((project / 'scripts' / 'dwm-status').read_text().replace('/sys/class/power_supply', str(root / 'power')))
    status.chmod(0o755)
    shutil.copy2(project / 'scripts' / 'dwm-bluetooth', bindir / 'dwm-bluetooth')
    shutil.copy2(project / 'scripts' / 'dwm-notifications', bindir / 'dwm-notifications')
    shutil.copy2(project / 'scripts' / 'dwm-action', bindir / 'dwm-action')
    script(bindir / 'dunstctl', r"""
case "$1" in
is-paused) if [ -f "$TRACE.paused" ]; then echo true; else echo false; fi ;;
set-paused) [ "$2" = toggle ]
    if [ -f "$TRACE.paused" ]; then rm "$TRACE.paused"; else touch "$TRACE.paused"; fi ;;
history) echo '[]' ;;
esac
""")
    bluetooth_power = root / 'bluetooth-power'
    bluetooth_power.write_text('yes\n')
    script(bindir / 'bluetoothctl', '''[ "$1" = show ]
printf 'Controller 00:11:22:33:44:55\nPowered: %s\n' "${BLUETOOTH_STATE:-$(cat "$BLUETOOTH_POWER")}"
''')
    script(bindir / 'dwm-wifi', "printf 'sample\\n' >> \"$TRACE.wifi\"\nprintf ' %s\\n' \"${WIFI_STATE:--}\"\n")
    script(bindir / 'dwm-weather', "printf 'sample\\n' >> \"$TRACE.weather\"\n" +
           "printf ' +72°F %s\\n' \"${WEATHER_STATE:-sunny}\"\n")
    trace = root / 'trace'
    env = dict(os.environ, PATH=f'{bindir}:/usr/bin:/bin', TRACE=str(trace),
               BLUETOOTH_POWER=str(bluetooth_power),
               XDG_STATE_HOME=str(root / 'state'), XDG_RUNTIME_DIR=str(root / 'runtime'))
    env.pop('DWM_KEEP_AWAKE', None)
    script(bindir / 'date', '''if [ "$1" = +%s ]; then printf '%s\n' "$TEST_TIME"; exit; fi
[ "$1" = '+%m/%d/%Y %I:%M %p' ]
printf '10/05/2026 09:07 PM\n'
''')
    script(bindir / 'pactl', '''case "$1" in
get-default-sink) echo "${SINK:-}" ;;
list) cat <<EOF
Sink #1
    Name: built-in
    Description: Built-in Audio Analog Stereo
    Volume: front-left: 32768 / 50% / -18.06 dB
    Mute: ${MUTE:-no}
    Active Port: ${PORT:-analog-output-speaker}
Sink #2
    Name: usb
    Description: USB Audio
    Volume: mono: 13107 / 20% / -41.94 dB
    Mute: no
    alsa.long_card_name = "Yichip USB-Audio-1.0 at usb-0000:00:14.0-4, full speed"
    Active Port: analog-output
Sink #3
    Name: bluez_output.headset
    Description: My Headset
    Volume: mono: 19661 / 30% / -31.37 dB
    Mute: no
    Active Port: headphone-output
EOF
;;
get-sink-volume|get-source-volume) printf 'Volume: front-left: 32768 / %s%% / -18.06 dB, front-right: 32768 / %s%% / -18.06 dB\n' "${VOLUME:-50}" "${VOLUME:-50}";;
get-sink-mute|get-source-mute) printf 'Mute: %s\n' "${MUTE:-no}";;
esac
''')
    script(bindir / 'brightnessctl', 'printf "intel_backlight,backlight,300,%s%%,1000\\n" "${LIGHT:-30}"\n')
    script(bindir / 'dunstify', 'printf "%s\\n" "$@" > "$TRACE"\n')
    script(bindir / 'paplay', '[ ! -e /proc/self/fd/9 ] || exit 1; printf "%s\\n" "$1" >> "$TRACE.sound"\n')
    script(bindir / 'xsetroot', 'printf "%s\\n" "$@" > "$TRACE.bar"\n')
    script(bindir / 'powerprofilesctl', 'printf "%s\\n" "${POWER_PROFILE:-balanced}"\n')

    clock = 1000

    def run(*args, **values):
        global clock
        clock += 20
        values.setdefault("TEST_TIME", str(clock))
        return subprocess.run([status, *args], env=dict(env, **values), check=True,
                              capture_output=True, text=True, timeout=10).stdout.strip()

    assert run('--once') == ' 73%    50%    30%    -    on   \x1a +72°F sunny\x1b    10/05/2026 09:07 pm'
    for bell in ('', ''):
        subprocess.run([bindir / 'dwm-action', 'do-not-disturb'], env=dict(env, TEST_TIME='1080'), check=True, timeout=5)
        assert f'\x1c{bell}\x1d' in Path(str(trace) + '.bar').read_text()
    awake = root / 'keep-awake'
    script(bindir / 'dwm-updates', 'echo checked >> "$TRACE.updates"\necho 3\n')
    run('--refresh', DWM_KEEP_AWAKE=str(awake))
    bar = Path(str(trace) + '.bar').read_text()
    assert 'sunny' in bar and ' 3\x1f' in bar
    assert Path(str(trace) + '.updates').exists()
    script(bindir / 'dwm-updates', 'echo 0\n')
    for color in ('\x05', '\x09'):
        run('--refresh', DWM_KEEP_AWAKE=str(awake))
        assert f'\x0b{color}\x01\x0c' in Path(str(trace) + '.bar').read_text()
        awake.touch()
    bar = Path(str(trace) + '.bar').read_text()
    assert '' not in bar and '\x1e' not in bar
    script(bindir / 'dwm-updates', 'echo "?"\n')
    run('--refresh')
    assert '' not in Path(str(trace) + '.bar').read_text()
    (bindir / 'dwm-updates').unlink()
    run('--check-battery')
    assert not trace.exists(), 'initial ac state should not notify'
    (mains / 'online').write_text('1\n')
    run('--check-battery')
    assert 'charger connected' in trace.read_text() and 'laptop is charging' in trace.read_text()
    time.sleep(0.05)
    assert Path(str(trace) + '.sound').read_text().strip().endswith('power-plug.oga')
    trace.unlink()
    (mains / 'online').write_text('0\n')
    run('--check-battery')
    assert 'charger unplugged' in trace.read_text() and 'running on battery' in trace.read_text()
    time.sleep(0.05)
    assert Path(str(trace) + '.sound').read_text().strip().endswith('power-unplug.oga')
    run('--refresh', MUTE='yes')
    bar = Path(str(trace) + '.bar').read_text()
    assert '  \x01 30%\x01  ' in bar
    assert '\x0f\x01 \x0473%\x01\x10  \x01 muted\x01' in bar
    assert '\x18\x04 on\x19\x01' in bar
    run('--refresh', POWER_PROFILE='power-saver')
    assert '\x0f\x02 \x0473%\x01\x10' in Path(str(trace) + '.bar').read_text()
    run('--refresh', BLUETOOTH_STATE='no')
    bar = Path(str(trace) + '.bar').read_text()
    assert '\x18\x05 off\x19\x01' in bar
    assert '\x0f\x01 \x0473%\x01\x10' in bar
    for value, icon in ((100, ''), (90, ''), (89, ''), (65, ''), (64, ''), (35, ''), (34, ''), (10, ''), (9, ''), (5, ''), (0, '')):
        (battery / 'capacity').write_text(str(value) + '\n')
        run('--refresh')
        color = chr(3 if value <= 10 else 2 if value <= 25 else 6 if value <= 50 else 4)
        assert f'\x01{icon} {color}{value}%\x01' in Path(str(trace) + '.bar').read_text()
    (battery / 'capacity').write_text('73\n')
    (battery / 'status').write_text('Charging\n')
    for value in (100, 101, 105):
        (battery / 'capacity').write_text(str(value))
        assert run('--once', TEST_TIME='2000').startswith(' 100%   ')
        run('--refresh', TEST_TIME='2000')
        assert '\x01 \x04100%\x01' in Path(str(trace) + '.bar').read_text()
    (battery / 'capacity').write_text('73')
    for frame, icon in enumerate(('', '', '', '', '', '')):
        timestamp = str(2000 + frame * 2)
        assert run('--once', MUTE='yes', TEST_TIME=timestamp).startswith(f'{icon} 73%    muted   ')
        run('--refresh', TEST_TIME=timestamp)
        assert f'\x0f\x01{icon} \x0473%\x01\x10 ' in Path(str(trace) + '.bar').read_text()
    (battery / 'status').write_text('Discharging\n')
    assert run('--once', TEST_TIME='2000').startswith(' 73%   ')
    (battery / 'status').write_text('Full\n')
    assert run('--once').startswith(' 73%   ')
    run('--refresh')
    assert '\x01 \x0473%\x01' in Path(str(trace) + '.bar').read_text()
    second = root / 'power/BAT1'
    second.mkdir()
    for name, value in {'type': 'Battery', 'capacity': '4', 'status': 'Charging'}.items():
        (second / name).write_text(value + '\n')
    run('--refresh', TEST_TIME='2000')
    bar = Path(str(trace) + '.bar').read_text()
    assert '\x01 \x0473%\x01' in bar
    assert '\x01 \x034%\x01\x10 ' in bar
    (second / 'present').write_text('0\n')
    (battery / 'present').write_text('0\n')
    assert run('--once').startswith('   ')

    check_clock(bar)
    for value, color in ((0, 3), (10, 3), (11, 2), (25, 2), (26, 6), (50, 6), (51, 4), (100, 4)):
        (battery / 'present').write_text('1\n')
        (battery / 'capacity').write_text(str(value))
        run('--refresh', VOLUME=str(value), LIGHT=str(value))
        bar = Path(str(trace) + '.bar').read_text()
        assert f'{chr(color)}{value}%\x01' in bar
        assert f'\x01 {value}%\x01' in bar
        icon = '' if value == 0 else '' if value < 50 else ''
        assert f'\x01{icon} {value}%\x01' in bar

    for volume, icon in (('0', ''), ('1', ''), ('49', ''), ('50', ''), ('100', '')):
        assert f'{icon} {volume}%' in run('--once', VOLUME=volume)

    for category, value, label in [('volume', '50', 'volume: 50%'),
                                    ('microphone', '50', 'microphone: 50%'),
                                    ('brightness', '30', 'brightness: 30%')]:
        run('--notify', category)
        args = trace.read_text().splitlines()
        assert f'string:x-dunst-stack-tag:dwm-{category}' in args
        assert f'int:value:{value}' in args and args[-1] == label
        assert args[args.index('-t') + 1] == '1500'
        check_clock(Path(str(trace) + '.bar').read_text())
    for sink, port, label in [
        ('built-in', 'analog-output-speaker', 'speakers: 50%'),
        ('built-in', 'analog-output-headphones', 'headphones: 50%'),
        ('usb', '', 'Yichip USB-Audio-1.0: 20%'),
        ('bluez_output.headset', '', 'My Headset: 30%'),
    ]:
        run('--notify', 'volume', SINK=sink, PORT=port)
        args = trace.read_text().splitlines()
        assert args[-1] == label and 'string:x-dunst-stack-tag:dwm-volume' in args
    run('--notify', 'volume', SINK='built-in', PORT='analog-output-headphones', MUTE='yes')
    assert trace.read_text().splitlines()[-2:] == ['int:value:0', 'headphones: muted']
    run('--notify', 'volume', MUTE='yes')
    assert trace.read_text().splitlines()[-2:] == ['int:value:0', 'volume: muted']
    assert 'control.muted' in trace.read_text().splitlines()
    run('--notify', 'volume', VOLUME='125')
    assert trace.read_text().splitlines()[-2:] == ['int:value:100', 'volume: 125%']

    script(bindir / 'dunstify', 'printf "notice\\n%s\\n" "$*" >> "$TRACE"\n')
    trace.write_text('')
    (battery / 'present').write_text('1\n')

    ac = root / 'power/AC'
    (ac / 'online').write_text('0\n')
    run('--check-battery')
    trace.write_text('')
    (ac / 'online').write_text('1\n')
    run('--check-battery')
    assert 'power.connected' in trace.read_text() and 'charger connected' in trace.read_text()
    run('--check-battery')
    assert trace.read_text().count('notice\n') == 1, 'plugged-in alert repeated while connected'
    (ac / 'online').write_text('0\n')
    run('--check-battery')
    assert 'charger unplugged' in trace.read_text()
    (ac / 'online').write_text('1\n')
    run('--check-battery')
    assert trace.read_text().count('notice\n') == 3, 'power alert did not rearm after disconnect'
    trace.write_text('')

    (ac / 'online').write_text('0\n')
    run('--check-battery')
    trace.write_text('')
    script(bindir / 'dunstify', r"""
if [ "$1" = -C ]; then
    echo "close $2" >> "$TRACE"
    exit 0
fi
printf "notice\n%s\n" "$*" >> "$TRACE"
echo 42
""")

    def charge(value, state='Discharging'):
        (battery / 'capacity').write_text(str(value) + '\n')
        (battery / 'status').write_text(state + '\n')
        run('--check-battery')
        return trace.read_text().count('notice\n')

    profile = root / 'profile'
    changes = root / 'changes'
    profile.write_text('performance\n')
    script(bindir / 'powerprofilesctl', r"""
case "$1" in
get) cat "${TRACE%/*}/profile" ;;
set) echo "$2" >> "${TRACE%/*}/changes"
     echo "$2" > "${TRACE%/*}/profile" ;;
esac
""")
    assert charge(21) == 0 and not changes.exists()
    assert charge(40) == 0
    assert charge(20) == 1
    assert 'battery.low' in trace.read_text()
    run('--refresh')
    assert '\x02 \x0220%\x01' in Path(str(trace) + '.bar').read_text()
    for value in (20, 19, 21, 20):
        assert charge(value) == 1, 'low battery alerts repeated around the threshold'
    assert changes.read_text().splitlines() == ['power-saver']
    assert trace.read_text().count('close 42') == 1
    assert charge(5) == 2
    assert '-u critical -t 0 -c battery.critical' in trace.read_text()
    run('--refresh')
    assert '\x02 \x035%\x01' in Path(str(trace) + '.bar').read_text()
    assert charge(4) == 2
    for state in ('Charging', 'Discharging', 'Charging', 'Discharging'):
        assert charge(5, state) == 2, 'plugging in briefly repeated a low-battery alert'
    assert changes.read_text().splitlines() == ['power-saver', 'performance', 'power-saver',
                                               'performance', 'power-saver']
    assert trace.read_text().count('close 42') == 2
    assert charge(50) == 2
    assert charge(80, 'Full') == 3
    for value, state in ((80, 'Full'), (79, 'Discharging'), (80, 'Charging'), (80, 'Full')):
        assert charge(value, state) == 3, 'charge-limit fluctuations repeated the full alert'
    assert 'battery.full' in trace.read_text()
    assert charge(70) == 3
    assert charge(20) == 4
    assert charge(105, 'Charging') == 5
    assert 'battery fully charged 100%' in trace.read_text()
    assert charge(100, 'Not charging') == 5
    (battery / 'present').write_text('0\n')
    run('--check-battery')
    assert trace.read_text().count('notice\n') == 5

    (battery / 'present').write_text('1\n')
    saved_trace = trace.read_text()
    charge(20)
    (ac / 'online').write_text('1\n')
    charge(5)
    assert trace.read_text().endswith('close 42\n')
    assert profile.read_text().strip() == 'performance'
    profile.write_text('power-saver\n')
    (ac / 'online').write_text('0\n')
    charge(19)
    (ac / 'online').write_text('1\n')
    charge(19)
    assert profile.read_text().strip() == 'power-saver', 'manual saver was disabled'
    profile.write_text('balanced\n')
    (ac / 'online').write_text('0\n')
    charge(30)
    trace.write_text(saved_trace)
    script(bindir / 'dunstify', 'exit 1\n')
    charge(30)
    charge(20)
    script(bindir / 'dunstify', 'printf "notice\\n%s\\n" "$*" >> "$TRACE"\n')
    assert charge(20) == 6, 'a failed notification was not retried'
    state_file = root / 'state/dwm/battery/BAT0'
    state_file.write_text('4 Full\n')
    assert charge(80, 'Full') == 6
    assert state_file.read_text() == '4 80\n', 'old alert state was not migrated'
    assert charge(79) == 6
    assert charge(80, 'Full') == 6
    assert charge(75) == 6
    assert charge(80, 'Full') == 7, 'full alert did not rearm after actual discharge'
    charge(30)
    (battery / 'capacity').write_text('20\n')
    script(bindir / 'dunstify', 'sleep 0.1\nprintf "notice\\n%s\\n" "$*" >> "$TRACE"\n')
    checks = [subprocess.Popen([status, '--check-battery'], env=env) for _ in range(4)]
    assert all(check.wait(timeout=3) == 0 for check in checks)
    assert trace.read_text().count('notice\n') == 8, 'concurrent checks duplicated the alert'
    (ac / 'online').write_text('1\n')
    charge(20)
    assert profile.read_text().strip() == 'balanced'
    (ac / 'online').write_text('0\n')
    (battery / 'present').write_text('0\n')

    script(bindir / 'pactl', 'exit 1\n')
    script(bindir / 'brightnessctl', 'exit 1\n')
    script(bindir / 'xbacklight', 'exit 1\n')
    assert run('--once') == '    n/a    n/a    -    on   \x1a +72°F sunny\x1b    10/05/2026 09:07 pm'

    (battery / 'present').write_text('1\n')
    (battery / 'capacity').write_text('70\n')
    (battery / 'status').write_text('Discharging\n')
    samples = Path(str(trace) + '.wifi')
    previous_samples = len(samples.read_text().splitlines())
    run('--refresh', TEST_TIME='5000')
    (battery / 'capacity').write_text('60\n')
    for second in (5001, 5005):
        run('--refresh', TEST_TIME=str(second), WIFI_STATE='+')
        assert '\x01 \x0460%' in Path(str(trace) + '.bar').read_text()
    run('--refresh', TEST_TIME='5007', WIFI_STATE='+')
    assert '\x01 \x0460%' in Path(str(trace) + '.bar').read_text()
    run('--notify', 'volume', TEST_TIME='5009', WIFI_STATE='+')
    assert ' -' in Path(str(trace) + '.bar').read_text()
    assert len(samples.read_text().splitlines()) == previous_samples + 1
    run('--refresh', TEST_TIME='5010', WIFI_STATE='+')
    assert ' +' in Path(str(trace) + '.bar').read_text()
    assert len(samples.read_text().splitlines()) == previous_samples + 2
    run('--refresh', TEST_TIME='4990')
    assert len(samples.read_text().splitlines()) == previous_samples + 3, 'clock rollback kept a stale sample'

    weather_samples = Path(str(trace) + '.weather')
    previous_weather = len(weather_samples.read_text().splitlines())
    run('--refresh', TEST_TIME='7000')
    for second in (7001, 7100, 7299):
        run('--refresh', TEST_TIME=str(second), WEATHER_STATE='cloudy')
        assert '\x1a +72°F sunny\x1b' in Path(str(trace) + '.bar').read_text()
    assert len(weather_samples.read_text().splitlines()) == previous_weather + 1
    run('--refresh', TEST_TIME='7300', WEATHER_STATE='cloudy')
    assert '\x1a +72°F cloudy\x1b' in Path(str(trace) + '.bar').read_text()
    assert len(weather_samples.read_text().splitlines()) == previous_weather + 2

    events = root / 'events'
    os.mkfifo(events)
    event_fd = os.open(events, os.O_RDWR)
    (root / 'light').write_text('30')
    script(bindir / 'brightnessctl', 'printf "intel_backlight,backlight,300,%s%%,1000\\n" "$(cat "$LIGHT")"\n')
    (bindir / 'udevadm').write_text("""#!/usr/bin/python3
import os, sys
from pathlib import Path
assert sys.argv[1:] == ['monitor', '--udev', '--subsystem-match=power_supply', '--subsystem-match=backlight']
Path(os.environ['MONITOR_PID']).write_text(str(os.getpid()))
with open(os.environ['EVENTS']) as events:
    for event in events:
        print('UDEV change ' + event.strip(), flush=True)
""")
    (bindir / 'udevadm').chmod(0o755)
    (bindir / 'xsetroot').write_text("""#!/usr/bin/python3
import json, os, sys
with open(os.environ['BAR_LOG'], 'a') as output:
    output.write(json.dumps(sys.argv[2]) + '\\n')
""")
    (bindir / 'xsetroot').chmod(0o755)
    counts = root / 'counts'
    script(bindir / 'dunstctl', 'if [ "$1" = is-paused ]; then echo false; exit; fi\necho count >> "$COUNTS"\nwhile [ ! -f "$COUNTS.ready" ]; do sleep 0.03; done\nprintf "[]\\n"\n')
    bar_log = root / 'bar.log'
    daemon = subprocess.Popen([status], env=dict(env, TEST_TIME='6000',
                              COUNTS=str(counts), EVENTS=str(events), LIGHT=str(root / 'light'),
                              MONITOR_PID=str(root / 'monitor.pid'), BAR_LOG=str(bar_log)))

    def wait_bar(text, limit=1.5):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            if bar_log.exists():
                lines = bar_log.read_text().splitlines()
                if lines and text in json.loads(lines[-1]):
                    return
            assert daemon.poll() is None, 'status daemon exited'
            time.sleep(0.02)
        raise AssertionError('bar did not update: ' + repr(text))

    try:
        wait_bar('\x01 \x0460%', 3)
        rendered = json.loads(bar_log.read_text().splitlines()[-1])
        check_clock(rendered)
        assert "\x10  \x01" in rendered
        (battery / 'capacity').write_text('5\n')
        os.write(event_fd, b'power_supply\n')
        wait_bar('\x02 \x035%\x01')
        (root / 'light').write_text('75')
        os.write(event_fd, b'backlight\n')
        wait_bar('\x01 75%\x01')
        assert 'sunny' not in bar_log.read_text()
        (root / 'counts.ready').touch()
        wait_bar('sunny')
        paints = len(bar_log.read_text().splitlines())
        os.write(event_fd, b'backlight\n')
        time.sleep(0.3)
        assert len(bar_log.read_text().splitlines()) == paints, 'unchanged status repainted'
        assert counts.read_text().splitlines() == ['count'], 'device events resampled notifications'
        (root / 'light').write_text('55')
        wait_bar('\x01 55%\x01', 7)
        bluetooth_power.write_text('no\n')
        wait_bar('\x18\x05 off\x19\x01', 7)
    finally:
        daemon.terminate()
        daemon.wait(timeout=3)
        os.close(event_fd)
    pid = int((root / 'monitor.pid').read_text())
    assert not Path(f'/proc/{pid}').exists(), 'device monitor survived status shutdown'

    history = [
        {'appname': 'mail', 'summary': 'older', 'timestamp': 1},
        {'appname': 'chat', 'summary': 'middle', 'timestamp': 2},
        {'appname': {'data': 'mail'}, 'summary': 'latest', 'timestamp': 3},
        {'appname': 'dwm-audio', 'summary': 'hidden', 'timestamp': 4},
    ]
    Path(str(trace) + '.history').write_text(json.dumps(history))
    script(bindir / 'dunstctl', 'cat "$TRACE.history"')
    script(status, 'exit 0')
    helper = bindir / 'dwm-notifications'
    assert subprocess.check_output([helper, '--count'], env=env).strip() == b'3'
    shutil.copy2(project / 'scripts/dwm_panel.py', bindir)
    script(bindir / 'dusk-menu', 'exit 1')
    subprocess.run([helper], env=env, check=True, timeout=3)
    assert subprocess.check_output([helper, '--count'], env=env).strip() == b'3'
    shown = subprocess.check_output([helper, '--show'], env=env, text=True, input='\n')
    assert shown.count('mail (2)') == 1 and 'hidden' not in shown
    assert shown.index('latest') < shown.index('older') < shown.index('chat (1)') < shown.index('middle')
    assert subprocess.check_output([helper, '--count'], env=env).strip() == b'0'

print('status, grouped notification history, battery alerts and device events: passed (commands mocked)')
