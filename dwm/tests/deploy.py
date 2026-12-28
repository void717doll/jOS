#!/usr/bin/env python3
import configparser
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

project = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory(prefix='dwm-deploy-') as directory:
    root = Path(directory)
    prefix = root / 'prefix'
    sessions = prefix / 'share/xsessions'
    sessions.mkdir(parents=True)
    for name in ('dwm', 'dwm-local', 'jwm', 'jwm-local', 'jvm', 'jvm-local'):
        (sessions / f'{name}.desktop').touch()

    bindir = root / 'bin'
    bindir.mkdir()
    trace = root / 'sudo'
    sudo = bindir / 'sudo'
    sudo.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TRACE"\n')
    sudo.chmod(0o755)
    git = bindir / 'git'
    git.write_text('#!/bin/sh\nset -eu\nprintf "%s\\n" "$*" >> "$TRACE"\n'
                   'case "$1:$3" in\n'
                   'clone:1)\n'
                   '    [ -d "${5%/*}" ]; mkdir -p "$5/.git"\n'
                   '    if [ "${5##*/}" = bin ]; then touch "$5/ss"; fi ;;\n'
                   '-C:config) printf "git:void717doll/bin.git\\n" ;;\n'
                   '-C:pull) [ "$4" = --ff-only ] ;;\n'
                   '-C:archive) tar -cf "$6" -C "$2" ss ;;\n'
                   '*) exit 1 ;;\nesac\n')
    git.chmod(0o755)
    curl = bindir / 'curl'
    curl.write_text('#!/bin/sh\nfor output do :; done\ntouch "$output"\n')
    curl.chmod(0o755)
    cargo = bindir / 'cargo'
    cargo.write_text('#!/bin/sh\nset -eu\n[ "$1 $2 $3 $4" = "install xcolor --locked --root" ]\n'
                     'printf "cargo %s\\n" "$*" >> "$TRACE"\n'
                     'cp /bin/true "$5/bin/xcolor"\n')
    cargo.chmod(0o755)
    home = root / 'home'
    home.mkdir()
    config_dir = root / 'config'
    config_dir.mkdir()
    associations = config_dir / 'mimeapps.list'
    associations.write_text('[Default Applications]\ntext/plain=editor.desktop;\n'
                            'video/mp4=old-player.desktop;\n'
                            '[Removed Associations]\nvideo/mp4=jos-mpv.desktop;other-player.desktop;\n')
    (bindir / 'vim').touch(mode=0o755)
    (bindir / 'libreoffice').touch(mode=0o755)
    for name, body in (
        ('dpkg-query', 'echo installed'),
        ('dconf', 'case "$1" in read) echo "${BACKGROUND:-}" ;; write) echo "$*" >> "$TRACE.dconf" ;; esac'),
    ):
        stub = bindir / name
        stub.write_text('#!/bin/sh\n' + body + '\n')
        stub.chmod(0o755)
    cache = bindir / 'kbuildsycoca6'
    cache.write_text('#!/bin/sh\nprintf "%s\\n" "$*" > "$TRACE.kde"\n')
    cache.chmod(0o755)
    cargo_home = root / 'cargo-home'
    (cargo_home / 'bin').mkdir(parents=True)
    env = dict(os.environ, HOME=str(home), PATH=f'{bindir}:/usr/bin:/bin', CARGO_HOME=str(cargo_home),
               XDG_CONFIG_HOME=str(config_dir), XDG_CONFIG_DIRS=str(root / "etc"), XDG_DATA_HOME=str(root / 'data'),
               PREFIX=str(prefix), TRACE=str(trace))
    subprocess.run([project / 'scripts/deploy.sh', '--session'], env=env,
                   check=True, capture_output=True, text=True, timeout=30)

    assert sorted(path.name for path in sessions.iterdir()) == ['jos.desktop']
    desktop = (sessions / 'jos.desktop').read_text()
    assert 'Name=jOS\n' in desktop
    assert f'Exec={prefix}/bin/dwm-session\n' in desktop
    assert 'DesktopNames=dwm\n' in desktop
    rule = config_dir / 'wireplumber/wireplumber.conf.d/60-jos-usb-audio.conf'
    assert rule.read_bytes() == (project / rule.name).read_bytes()
    assert not (prefix / 'bin/xcolor').exists()
    if Path('/usr/share/applications/mpv.desktop').is_file():
        menu = config_dir / 'menus/applications.menu'
        assert '<DefaultAppDirs/>' in menu.read_text()
        menu.write_text('<Menu><Name>Custom</Name></Menu>')
        mimeapps = configparser.ConfigParser(interpolation=None)
        mimeapps.read(associations)
        for mime in ('audio/mpeg', 'video/mp4', 'image/png'):
            assert mimeapps['Default Applications'][mime].split(';')[0] == 'jos-mpv.desktop'
            assert mimeapps['Added Associations'][mime] == 'jos-mpv.desktop;'
        assert mimeapps['Default Applications']['text/plain'] == 'vim.desktop;editor.desktop;'
        for mime in ('text/plain', 'text/x-python', 'text/x-csrc', 'application/json', 'application/x-shellscript'):
            assert mimeapps['Added Associations'][mime] == 'vim.desktop;code.desktop;codium.desktop;'
        assert 'x-scheme-handler/https' not in mimeapps['Default Applications']
        assert mimeapps['Default Applications']['video/mp4'] == 'jos-mpv.desktop;old-player.desktop;'
        assert mimeapps['Removed Associations']['video/mp4'] == 'other-player.desktop;'
        assert (root / 'data/applications/jos-mpv.desktop').is_file()
        assert Path(f'{trace}.kde').read_text().strip() == '--noincremental'

    calls = trace.read_text().splitlines()
    assert f'clone --depth 1 https://github.com/void717doll/bin {home / "bin"}' in calls
    assert (home / 'bin/.git').is_dir()
    assert 'make install' in calls
    assert f'clone --depth 1 https://github.com/dharmx/walls {home / "Pictures/walls"}' in calls
    assert (home / 'Pictures/walls/.git').is_dir()
    archive = next(call for call in calls if ' archive ' in call)
    assert not Path(archive.split()[-2]).parent.exists()
    remove = next(call for call in calls if call.startswith('rm -f '))
    for name in ('dwm.desktop', 'dwm-local.desktop', 'jwm.desktop',
                 'jwm-local.desktop', 'jvm.desktop', 'jvm-local.desktop'):
        assert f'/usr/share/xsessions/{name}' in remove
    assert any(call.endswith(f'{prefix}/share/xsessions/jos.desktop /usr/share/xsessions/jos.desktop')
               for call in calls)

    trace.write_text('')
    subprocess.run([project / 'scripts/deploy.sh'], env=env,
                   check=True, capture_output=True, text=True, timeout=30)
    calls = trace.read_text().splitlines()
    if Path('/usr/share/applications/mpv.desktop').is_file():
        assert menu.read_text() == '<Menu><Name>Custom</Name></Menu>'
    assert calls[1] == f'-C {home / "bin"} pull --ff-only'
    assert calls[3] == 'make install'
    assert all('dharmx/walls' not in call for call in calls)
    assert all(not call.startswith('cargo ') for call in calls)

    for name, body in (
        ('fc-scan', 'printf "mock font\\n"\n'),
        ('fc-cache', 'exit 0\n'),
    ):
        stub = bindir / name
        stub.write_text('#!/bin/sh\n' + body)
        stub.chmod(0o755)

    fresh_prefix = root / 'fresh'
    picker = cargo_home / 'bin/xcolor'
    picker.write_text('#!/bin/sh\nprintf "#123456\\n"\n')
    picker.chmod(0o755)
    fresh_env = dict(env, PREFIX=str(fresh_prefix))
    deploy = project.parent / 'deploy.sh'
    xinitrc = home / '.xinitrc'
    xinitrc.write_text('')
    trace.write_text('')
    result = subprocess.run([deploy], env=fresh_env,
                            check=True, capture_output=True, text=True, timeout=30)
    assert xinitrc.read_text() == f'#!/bin/sh\nexport XDG_SESSION_TYPE=x11\nexec "{fresh_prefix}/bin/dwm-session"\n'
    assert os.access(xinitrc, os.X_OK)
    assert not (fresh_prefix / 'bin/xcolor').exists()
    assert 'run startx from a tty' in result.stdout
    calls = trace.read_text().splitlines()
    packages = next(call.split() for call in calls if call.startswith(('apt-get install ', 'pacman -S ')))
    assert {'vim', 'pipewire', 'pipewire-pulse', 'wireplumber', 'power-profiles-daemon'} <= set(packages)
    if packages[0] == 'apt-get':
        assert {'libreoffice-gtk3', 'dconf-cli', 'libxdamage-dev'} <= set(packages)
    else:
        assert 'libxdamage' in packages
    background = '/org/libreoffice/registry/org.openoffice.Office.Common/Appearance/UseOnlyWhiteDocBackground'
    assert Path(f'{trace}.dconf').read_text().strip().splitlines()[-1] == f'write {background} false'
    Path(f'{trace}.dconf').unlink()
    assert 'xdg-desktop-portal-gtk' in packages
    assert ('kde-style-breeze' if packages[0] == 'apt-get' else 'breeze') in packages
    assert not {'cargo', 'rust', 'rustc'} & set(packages)
    assert all(not call.startswith('cargo ') for call in calls)
    assert any(call.endswith(' /usr/local/bin/dwm-slock') for call in calls)
    assert all('/usr/share/xsessions/' not in call for call in calls)
    assert (fresh_prefix / 'share/fonts/ttf-all-the-icons/fontawesome.ttf').is_file()

    xclip = bindir / 'xclip'
    xclip.write_text('#!/bin/sh\ncat\n')
    xclip.chmod(0o755)
    if not shutil.which('xcolor', path=env['PATH']):
        result = subprocess.run([fresh_prefix / 'bin/col'], env=fresh_env,
                                check=True, capture_output=True, text=True, timeout=5)
        assert result.stdout == '#123456\n'

    xinitrc.write_text('# existing session\n')
    picker.unlink()
    trace.write_text('')
    result = subprocess.run([deploy, 'setup'], env=dict(fresh_env, BACKGROUND='true'),
                            check=True, capture_output=True, text=True, timeout=30)
    assert not Path(f'{trace}.dconf').exists()
    assert xinitrc.read_text() == '# existing session\n'
    assert f'startx "{fresh_prefix}/bin/dwm-session"' in result.stdout
    if not shutil.which('xcolor', path=env['PATH']):
        calls = trace.read_text().splitlines()
        assert calls.count(f'cargo install xcolor --locked --root {fresh_prefix}') == 1
        assert os.access(fresh_prefix / 'bin/xcolor', os.X_OK)

print('session menu, first install and existing xinitrc: passed (sudo and downloads mocked)')
