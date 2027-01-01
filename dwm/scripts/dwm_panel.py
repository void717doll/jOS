import subprocess
from contextlib import contextmanager


@contextmanager
def panel(name):
    with subprocess.Popen(['dusk-menu', '--panel', name], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        try:
            yield window
        except BrokenPipeError:
            pass
        finally:
            if window.poll() is None:
                window.terminate()


def draw(window, rows):
    # a blank line ends a frame. tabs separate equal-width cells.
    lines = []
    for row in rows:
        cells = []
        for action, label, highlight in row:
            text = label.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')
            cells.append(f'{"*" if highlight else "-"}{action}:{text}')
        lines.append('\t'.join(cells))
    window.stdin.write('\n'.join(lines) + '\n\n')
    window.stdin.flush()


def cell(label, action='', highlight=False):
    return action, label, highlight
