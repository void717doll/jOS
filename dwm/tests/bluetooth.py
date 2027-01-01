#!/usr/bin/env python3
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

project = Path(__file__).resolve().parents[1]


def script(path, body):
    path.write_text(body)
    path.chmod(0o755)


with tempfile.TemporaryDirectory(prefix='dwm-bluetooth-') as directory:
    root = Path(directory)
    bindir = root / 'bin'
    bindir.mkdir()
    (bindir / 'menu-common.sh').symlink_to(project / 'scripts/menu-common.sh')
    helper = bindir / 'dwm-bluetooth'
    radios = root / 'radios'
    switch = root / 'switch'
    source = (project / 'scripts' / 'dwm-bluetooth').read_text()
    script(helper, source.replace('/sys/class/rfkill', str(radios)).replace('/dev/rfkill', str(switch)))
    shutil.copy2(project / 'scripts' / 'dwm-action', bindir / 'dwm-action')
    trace, menus, choices, state = [root / name for name in ('trace', 'menus', 'choices', 'state')]
    address = 'AA:BB:CC:DD:EE:FF'
    name = 'headphones $(touch should-not-exist)'
    label = f'pair  {name} [{address}]'
    env = dict(os.environ, PATH=f'{bindir}:/usr/bin:/bin', TRACE=str(trace), MENUS=str(menus),
               XDG_RUNTIME_DIR=str(root), CHOICES=str(choices), STATE=str(state), DEVICE_NAME=name, ADDRESS=address)
    script(bindir / 'bluetoothctl', '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
a = sys.argv[1:]
state = Path(os.environ['STATE'])
s = json.loads(state.read_text())
with open(os.environ['TRACE'], 'a') as out:
    out.write(json.dumps(a) + '\\n')
if os.environ.get('FAIL') in a:
    sys.exit(1)
if a == ['show']:
    if os.environ.get('NO_CONTROLLER') and not Path('switch').exists():
        print('No default controller available')
    else:
        print('Controller 00:11:22:33:44:55')
        print('Alias: Powered: yes')
        print('Powered: ' + s['powered'])
elif a == ['devices', 'Connected']:
    if s['connected'] == 'yes':
        print('Device ' + os.environ['ADDRESS'] + ' ' + os.environ['DEVICE_NAME'])
elif a in (['devices'], ['devices', 'Paired']):
    if len(a) == 1 or s['paired'] == 'yes':
        print('Device ' + os.environ['ADDRESS'] + ' ' + os.environ['DEVICE_NAME'])
    print('Device 11:22:33:44:55:66 ' + os.environ['DEVICE_NAME'])
    print('Device invalid ignored')
elif a == ['info', '11:22:33:44:55:66']:
    print('Icon: input-keyboard')
elif a == ['info', os.environ['ADDRESS']]:
    print(os.environ.get('AUDIO', 'Icon: audio-headphones'))
    if 'LEVEL' in os.environ:
        level = int(os.environ['LEVEL'])
        print(f'Battery Percentage: {level:#04x} ({level})')
    print('Name: ' + os.environ['DEVICE_NAME'])
    for prop in ('paired', 'connected', 'trusted'):
        print(prop.capitalize() + ': ' + s[prop])
elif a == ['--agent', 'NoInputNoOutput', 'pair', os.environ['ADDRESS']]:
    assert s['paired'] == 'no'
    if not os.environ.get('PAIR_CANCEL'):
        s['paired'] = 'yes'
elif a[0] == 'power':
    s['powered'] = 'yes' if a[1] == 'on' else 'no'
elif a[0] in ('connect', 'disconnect', 'trust', 'untrust', 'remove'):
    assert a[1:] == [os.environ['ADDRESS']]
    if a[0] in ('connect', 'disconnect'):
        s['connected'] = 'yes' if a[0] == 'connect' else 'no'
    elif a[0] in ('trust', 'untrust'):
        s['trusted'] = 'yes' if a[0] == 'trust' else 'no'
    else:
        s['paired'] = s['trusted'] = s['connected'] = 'no'
elif a != ['--timeout', '8', 'scan', 'on']:
    sys.exit(9)
state.write_text(json.dumps(s))
''')
    script(bindir / 'dusk-menu', '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with open(os.environ['MENUS'], 'a') as out:
    out.write(json.dumps(sys.stdin.read().splitlines()) + '\\n')
path = Path(os.environ['CHOICES'])
choices = json.loads(path.read_text())
if not choices or choices[0] is None:
    sys.exit(1)
print(choices.pop(0))
path.write_text(json.dumps(choices))
''')
    notices = root / 'notices'
    script(bindir / 'dunstify', '#!/bin/sh\necho "$@" >> notices\n')

    def run(selections=(), args=(), **values):
        trace.write_text('')
        menus.write_text('')
        choices.write_text(json.dumps(selections))
        state.write_text(json.dumps({prop: values.pop(prop, 'no') for prop in
                                    ('paired', 'connected', 'trusted')} |
                                   {'powered': values.pop('powered', 'yes')}))
        command = [helper, *args] if args else [bindir / 'dwm-action', 'bluetooth']
        result = subprocess.run(command, env=dict(env, **values), cwd=root,
                                capture_output=True, text=True, timeout=5)
        return result, [json.loads(line) for line in trace.read_text().splitlines()]

    for powered, text, color in (('yes', 'on', 4), ('no', 'off', 5)):
        result, calls = run(args=['--status'], powered=powered)
        assert result.returncode == 0 and result.stdout == f' {text}\n'
        assert calls == ([['show'], ['devices', 'Connected']] if powered == 'yes' else [['show']])
        assert not menus.read_text()
        result, calls = run(args=['--color'], powered=powered)
        assert result.returncode == 0 and result.stdout == f'\x18{chr(color)} {text}\x19\x01\n'
    for values in ({'FAIL': 'show'}, {'NO_CONTROLLER': 'yes'}):
        result, calls = run(args=['--color'], **values)
        assert result.returncode == 0 and result.stdout == '\x18\x05 n/a\x19\x01\n'
        assert not result.stderr and not menus.read_text()

    for level, expected in [('0', '0%'), ('60', '60%'), ('100', '100%'), ('255', 'on')]:
        result, _ = run(args=['--status'], connected='yes', LEVEL=level)
        assert result.stdout == f' {expected}\n', result.stderr
    result, _ = run(args=['--status'], connected='yes', LEVEL='80', AUDIO='Icon: input-mouse')
    assert result.stdout == ' on\n'
    result, calls = run([f'disconnect  {name}  60%'], connected='yes', paired='yes', LEVEL='60')
    assert result.returncode == 0 and calls[-1] == ['disconnect', address]

    for level in (21, 20, 19, 20, 10, 9, 12, 16, 10, 25, 8):
        result, _ = run(args=['--color'], connected='yes', LEVEL=str(level))
        assert result.returncode == 0, result.stderr
    alerts = notices.read_text().splitlines()
    assert len(alerts) == 4
    assert '-u normal' in alerts[0] and alerts[0].endswith(f'{name} · 20%')
    for alert, level in zip(alerts[1:], (10, 10, 8)):
        assert '-u critical' in alert and alert.endswith(f'{name} · {level}%')

    scan = 'scan for audio devices'
    pair = ['--agent', 'NoInputNoOutput', 'pair', address]
    result, calls = run([scan, label])
    assert result.returncode == 0, result.stderr
    assert ['--timeout', '8', 'scan', 'on'] in calls and pair in calls
    assert calls[-2:] == [['trust', address], ['connect', address]]
    assert not (root / 'should-not-exist').exists()
    assert [json.loads(line) for line in menus.read_text().splitlines()] == [
        [scan, 'disable bluetooth'], [label, scan]]
    result, calls = run([label], args=['--scan'], PAIR_CANCEL='yes')
    assert result.returncode != 0
    assert ['trust', address] not in calls and ['connect', address] not in calls
    assert run([scan], FAIL='scan')[0].returncode != 0

    for action, connected in [('connect', 'no'), ('disconnect', 'yes')]:
        selection = [f'{action}  {name}']
        result, calls = run(selection, paired='yes', connected=connected,
                            AUDIO='UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)')
        assert result.returncode == 0 and calls[-1] == [action, address]
        assert pair not in calls and ['devices', 'Paired'] in calls
        if action == 'connect':
            assert ['trust', address] in calls
        assert run(selection, FAIL=action, paired='yes', connected=connected)[0].returncode != 0

    forget = ['forget a device', f'forget  {name} [{address}]']
    result, calls = run(forget + ['forget'], paired='yes')
    assert result.returncode == 0 and calls[-1] == ['remove', address]
    for selections in ([], [''], ['arbitrary'], forget + ['cancel']):
        result, calls = run(selections, paired='yes')
        assert result.returncode == 0
        assert all(call[0] in ('show', 'devices', 'info') for call in calls)
    result, calls = run(['enable bluetooth', None], powered='no')
    assert result.returncode == 0 and ['power', 'on'] in calls
    assert json.loads(menus.read_text().splitlines()[0]) == ['enable bluetooth']
    result, calls = run(['disable bluetooth'])
    assert result.returncode == 0 and calls[-1] == ['power', 'off']
    for values in ({'FAIL': 'show'}, {'FAIL': 'devices'}, {'NO_CONTROLLER': 'yes'}):
        assert run(**values)[0].returncode != 0

    radio = radios / 'rfkill0'
    radio.mkdir(parents=True)
    (radio / 'type').write_text('bluetooth')
    (radio / 'soft').write_text('1')
    result, calls = run(args=['--status'], NO_CONTROLLER='yes', FAIL='show')
    assert result.stdout == ' off\n' and not switch.exists()
    result, calls = run([None], NO_CONTROLLER='yes')
    assert result.returncode == 0 and not switch.exists()
    result, calls = run(['enable bluetooth', None], NO_CONTROLLER='yes', powered='no')
    assert result.returncode == 0 and ['power', 'on'] in calls
    assert switch.read_bytes() == bytes([0, 0, 0, 0, 2, 3, 0, 0])

print('bluetooth audio menus, pairing, device actions, scanning, power, cancellation and errors: passed (commands mocked)')
