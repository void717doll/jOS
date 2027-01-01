import struct
import subprocess
from contextlib import contextmanager


@contextmanager
def panel(name):
    try:
        with subprocess.Popen(['dusk-menu', '--panel', name], text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
            try:
                yield window
            finally:
                if window.poll() is None:
                    window.terminate()
    except BrokenPipeError:
        pass


def draw(window, rows):
    lines = []
    for row in rows:
        cells = []
        for action, label, highlight in row:
            text = label.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')
            cells.append(f'{"*" if highlight else "-"}{action}:{text}')
        lines.append('\t'.join(cells))
    data = '\n'.join(lines).encode()
    window.stdin.buffer.write(struct.pack('=I', len(data)) + data)
    window.stdin.buffer.flush()


def cell(label, action='', highlight=False):
    return action, label, highlight
