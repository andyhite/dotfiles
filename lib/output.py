"""Terminal styling stays out of redirected output and never carries meaning alone."""
import os
import shutil
import sys


MARKS = {
    'ok': ('✓', 'ok', '32'), 'add': ('+', '+', '32'), 'change': ('~', '~', '36'),
    'skip': ('·', '-', '2'), 'warn': ('!', '!', '33'), 'fail': ('✗', 'x', '31'),
    'remove': ('−', '-', '31'), 'info': ('›', '>', '36'),
}


def style(text, code, stream=None):
    stream = stream or sys.stdout
    if not stream.isatty() or 'NO_COLOR' in os.environ or os.getenv('TERM') == 'dumb':
        return str(text)
    return f'\033[{code}m{text}\033[0m'


def title(command, target='', dry=False):
    parts = [style(f'dot {command}', '1;36')]
    if dry:
        parts.append(style('DRY RUN', '1;33'))
    if target:
        parts.append(target)
    print('  '.join(parts), flush=True)


def section(label):
    print('\n' + style(label, '1'), flush=True)


def row(kind, label, detail='', width=18, *, stream=None):
    stream = stream or sys.stdout
    glyph, fallback, color = MARKS[kind]
    if (stream.encoding or '').lower() != 'utf-8':
        glyph = fallback
    prefix = '  ' + style(glyph, color, stream) + ' '
    if detail:
        if stream.isatty() and max(width, len(label)) + len(detail) + 6 > shutil.get_terminal_size().columns:
            detail = '\n      ' + detail
        else:
            label = label.ljust(width)
            detail = '  ' + detail
    print(prefix + style(label, color if kind in ('warn', 'fail') else '1', stream) + detail,
          file=stream, flush=True)


def error(message):
    row('fail', 'dot:', str(message), width=0, stream=sys.stderr)
