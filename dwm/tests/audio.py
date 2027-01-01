import json
import runpy
from pathlib import Path
from unittest.mock import patch

audio = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/dwm-audio-notify'))
usb = {'name': 'alsa_card.usb-Yichip', 'properties': {
    'alsa.long_card_name': 'Yichip USB-Audio at usb-0000', 'device.bus': 'usb'}}
bluetooth = {'name': 'bluez_card.01', 'properties': {'device.description': 'buds & mic'}}
jack = {'name': 'alsa_card.pci', 'properties': {}, 'ports': {
    'analog-output-headphones': {'availability': 'available', 'type': 'Headphones',
                                  'description': 'Headphones'}}}

snapshots = iter([[usb], [usb], [], [usb], [usb, jack], [usb, jack, bluetooth], [usb, jack]])
paused = iter([False, False, False, False, True])


def output(command, timeout, **kwargs):
    global active
    if command == ['pactl', 'get-default-sink']:
        return 'default'
    if command[-1] == 'sinks':
        return json.dumps([{'name': 'default', 'properties': {'device.name': active['name']},
                            'active_port': 'phones', 'ports': [{'name': 'phones', 'type': 'Headphones'}]}])

    if command == ['dunstctl', 'is-paused']:
        return b'true' if next(paused) else b'false'
    assert command == ['pactl', '-f', 'json', 'list', 'cards']
    cards = next(snapshots)
    active = cards[-1] if cards else jack
    return json.dumps(cards)


with patch('subprocess.Popen') as monitor, patch('subprocess.check_output', output), \
        patch('subprocess.run') as run, patch('time.sleep'), patch.object(Path, 'is_file', return_value=True):
    monitor.return_value.stdout = [b"Event 'change' on sink #1\n"] + [b"Event 'change' on card #2\n"] * 6
    audio['watch']()
    monitor.return_value.terminate.assert_called_once()
    commands = [call.args[0] for call in run.call_args_list]
    assert len([cmd for cmd in commands if cmd[-1] == 'pause-playing']) == 2
    assert [cmd[-2:] for cmd in commands if cmd[0] == 'dunstify'] == [
        ['audio disconnected', 'Yichip USB-Audio'],
        ['audio connected', 'Yichip USB-Audio'],
        ['audio connected', 'Headphones'],
        ['audio connected', 'buds &amp; mic'],
    ]
    assert [Path(cmd[-1]).name for cmd in commands if cmd[0] == 'paplay'] == [
        'device-removed.oga', 'device-added.oga', 'device-added.oga', 'device-added.oga']
