import platform
import re
import subprocess


DEVICES = {'macos': ('desktop', 'laptop'), 'linux': ('vm', 'desktop', 'laptop')}


def hostname(value):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', value):
        raise ValueError('expected a computer name, not a path')
    return value


def target_layers(root, target):
    parts = target.split('/')
    if len(parts) not in (2, 3) or parts[1] not in DEVICES.get(parts[0], ()):
        raise ValueError('expected OS/device[/hostname], e.g. macos/desktop or linux/vm')
    if len(parts) == 3:
        hostname(parts[2])
    layers = [root / 'common']
    for part in parts:
        layers.append(layers[-1] / f'_{part}')
    return layers


def detect(home, device=None, host=None):
    overrides = home / '.config/dot/profile'
    if overrides.exists():
        for line in overrides.read_text().splitlines():
            key, _, value = line.partition('=')
            if key == 'device':
                device = device or value
            elif key == 'host':
                host = host or value
            else:
                raise ValueError('invalid local profile')
    system = platform.system()
    if system == 'Darwin':
        os_name = 'macos'
        if not device:
            # A Studio can expose an empty AppleSmartBattery service. Only pmset's
            # internal battery counts, not a UPS or the current AC power source.
            battery = subprocess.check_output(['pmset', '-g', 'batt'])
            device = 'laptop' if b'InternalBattery' in battery else 'desktop'
        if not host:
            host = subprocess.check_output(['scutil', '--get', 'LocalHostName'], text=True).strip()
    elif system == 'Linux':
        os_name = 'linux'
        # Headless cloud images don't always ship systemd-detect-virt.
        device = device or 'vm'
        host = host or platform.node()
    else:
        raise ValueError(f'unsupported OS: {system}')
    return f'{os_name}/{device}/{hostname(host)}'
