import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from lib import files, output, packages, provision
from lib.bootstrap import pull, remote, seed_local
from lib.layers import detect, target_layers

ROOT = Path(__file__).resolve().parents[1]


def arguments(argv):
    parser = argparse.ArgumentParser(prog='dot', description='Layered dotfiles for Macs and Linux VMs')
    commands = parser.add_subparsers(dest='command', required=True, title='commands', metavar='COMMAND')
    for name, summary in {
        'sync': 'deploy files, update tools and configure services',
        'layers': 'show active layers in precedence order',
        'packages': 'list resolved packages',
        'explain': 'show the source of a package or home path',
        'diff': 'show pending file actions or compare two tracked profiles',
        'status': 'check for missing files, broken links and copy drift',
        'doctor': 'check configuration and provisioning prerequisites',
        'capture': 'bring a changed application copy back into Git',
        'remote': 'sync a Linux VM over SSH from origin',
    }.items():
        cmd = commands.add_parser(name, help=summary, description=summary, allow_abbrev=False)
        if name in ('layers', 'packages', 'explain'):
            cmd.add_argument('--target', metavar='OS/DEVICE[/HOST]', help='ignore local overrides')
        if name in ('explain', 'capture', 'remote'):
            cmd.add_argument('name')
        if name == 'diff':
            cmd.add_argument('--between', nargs=2, metavar=('FROM', 'TO'))
        if name == 'sync':
            scope = cmd.add_mutually_exclusive_group()
            scope.add_argument('--files', action='store_true', help='sync configuration files only')
            scope.add_argument('--tools', action='store_true', help='install and upgrade tools only')
            cmd.add_argument('--pull', action='store_true', help='fast-forward the checkout before syncing')
            cmd.add_argument('--backup', action='store_true', help='back up conflicting files before replacing')
            cmd.add_argument('--host', help='save a computer name instead of detecting it')
            cmd.add_argument('--device', choices=['desktop', 'laptop', 'vm'])
        if name in ('sync', 'capture', 'remote'):
            cmd.add_argument('--dry-run', action='store_true', help='preview changes without applying them')
    parser.set_defaults(host=None, device=None, target=None, backup=False, dry_run=False)
    return parser.parse_args(argv)


def compare(root, home, targets):
    left, right = [target_layers(root, target) for target in targets]
    output.title('diff', ' -> '.join(targets))
    count = 0
    for part, a, b in [('package', packages.resolve(left), packages.resolve(right)),
                       ('file', files.plan(root, home, left), files.plan(root, home, right))]:
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) != b.get(key):
                kind = 'add' if key not in a else 'remove' if key not in b else 'change'
                output.row(kind, part, key, width=7)
                count += 1
    if not count:
        output.row('ok', 'No differences')


def describe(spec):
    if spec is None:
        return 'required'
    if spec is False:
        return 'excluded'
    if isinstance(spec, str):
        return spec
    details = [spec.get('via', '')]
    for field, value in spec.items():
        if field == 'postInstall':
            details.extend('completion: ' + ' '.join(job['zshCompletion']) for job in value)
        elif field == 'update':
            details.append('update: ' + ' '.join(value))
        elif field != 'via':
            details.append(f'{field}: {value}')
    return '  '.join(filter(None, details))


def inspect(args, root, home, layers):
    resolved = packages.resolve(layers)
    local = home / '.config/dot'
    private = packages.read_packages(local) if local in layers else {}
    if args.command == 'packages':
        visible = [(name, spec) for name, spec in resolved.items() if name not in private]
        width = max((len(name) for name, _ in visible), default=0)
        if sys.stdout.isatty():
            output.section(f'  {"Package":<{width}}  {"Source":<10}  Version / ID')
        for name, spec in visible:
            if not sys.stdout.isatty():
                print(name, spec['via'], spec.get('id', name), spec.get('version', ''))
                continue
            detail = '  '.join(filter(None, [spec.get('version'), spec.get('id')]))
            source = output.style(spec['via'].ljust(10), '36')
            print(f'  {name:<{width}}  {source}  {detail}'.rstrip())
        if private:
            output.row('skip', 'Local overrides hidden')
        return
    name = args.name
    if name in private:
        output.row('skip', 'Local override hidden')
        return
    found = False
    for layer in layers:
        if layer == local:
            continue
        raw = packages.read_packages(layer)
        if name in raw:
            found = True
            output.row('info', str(layer.relative_to(root)), describe(raw[name]))
    if found:
        output.row('ok', name, describe(resolved.get(name, False)))
        return
    path = Path(name.removeprefix('~/'))
    if path.is_absolute():
        path = path.relative_to(home)
    entry = files.plan(root, home, layers).get(str(path))
    if not entry:
        raise ValueError('unknown package or managed file')
    output.row('info', f'~/{path}', f'{entry.kind} from {entry.source.relative_to(root)}')


def run(args, root, home):
    cmd = args.command
    if cmd == 'remote':
        output.title(cmd, dry=args.dry_run)
        remote(args.name, args.dry_run)
        return 0
    if cmd == 'diff' and args.between:
        compare(root, home, args.between)
        return 0
    target = args.target or detect(home, args.device, args.host)
    layers = target_layers(root, target)
    if not args.target:
        layers.append(home / '.config/dot')
    os_name = target.partition('/')[0]
    if cmd not in ('packages', 'layers') or sys.stdout.isatty():
        label = cmd
        if cmd == 'sync':
            label += ' --files' if args.files else ' --tools' if args.tools else ''
        output.title(label, target, args.dry_run)
    if cmd == 'layers':
        for index, layer in enumerate(layers):
            path = '~/.config/dot (local)' if layer == home / '.config/dot' else str(layer.relative_to(root))
            if sys.stdout.isatty():
                print('  ' + output.style(f'{index + 1:02}', '36') + '  ' + path)
            else:
                print(path)
        return 0
    if cmd in ('packages', 'explain'):
        inspect(args, root, home, layers)
        return 0
    if cmd == 'doctor' or (cmd == 'sync' and not args.files):
        resolved = packages.resolve(layers)
    if cmd == 'sync' and args.tools:
        failures = provision.install(root, home, os_name, resolved, args.dry_run, backup=args.backup)
        return report(failures, args.dry_run)
    entries = files.plan(root, home, layers)
    if cmd == 'capture':
        files.capture(home, entries, args.name, args.dry_run)
        return 0
    if cmd in ('status', 'diff', 'doctor'):
        clean = files.reconcile(home, entries)
        if cmd == 'doctor':
            output.section('Prerequisites')
            for tool in ('git', 'curl', 'uv', 'mise', 'brew' if os_name == 'macos' else 'apt-get'):
                path = shutil.which(tool)
                if path:
                    output.row('ok', tool, path)
                else:
                    output.row('fail', tool, 'not on PATH')
                    clean = False
        return int(not clean)
    output.section('Files')
    seed_local(home, args.device, args.host, args.dry_run)
    if not files.reconcile(home, entries, apply=True, dry_run=args.dry_run, backup=args.backup):
        output.error('Resolve conflicts before continuing. Use --backup to save originals before replacing.')
        return 1
    if not args.files:
        failures = provision.install(root, home, os_name, resolved, args.dry_run, backup=args.backup)
        if not failures:
            failures = provision.finish(root, home, os_name, resolved, args.dry_run)
        return report(failures, args.dry_run)
    return 0


def report(failures, dry):
    print()
    if failures:
        output.error('Failed: ' + ', '.join(dict.fromkeys(failures)))
        return 1
    output.row('ok', 'Preview complete. No changes applied.' if dry else 'Provisioning complete')
    return 0


def main():
    try:
        argv = sys.argv[1:]
        args = arguments(argv)
        if args.command == 'sync' and args.pull:
            pull(ROOT, args.dry_run, [arg for arg in argv if arg != '--pull'])
        return run(args, ROOT, Path.home())
    except subprocess.CalledProcessError as error:
        # Installer arguments can contain a private package URL.
        output.error(f'subprocess failed (exit {error.returncode})')
    except (ValueError, OSError) as error:
        output.error(error)
    return 1


if __name__ == '__main__':
    sys.exit(main())
