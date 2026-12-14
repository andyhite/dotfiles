import json
import os
import re
import subprocess

from lib import output


def seed_local(home, device, host, dry_run):
    local = home / '.config/dot'
    if local.is_symlink() or local.parent.is_symlink():
        raise ValueError('refusing to write through a symlinked local configuration directory')

    def seed(path, text):
        output.row('add', 'seed', f'~/{path.relative_to(home)}')
        if not dry_run:
            local.mkdir(parents=True, exist_ok=True, mode=0o700)
            with open(path, 'x', opener=lambda p, flags: os.open(p, flags, 0o600)) as dest:
                dest.write(text)

    profile = local / 'profile'
    choices = {key: value for key, value in [('device', device), ('host', host)] if value}
    if choices:
        if profile.exists():
            saved = profile.read_text().splitlines()
            if any(f'{key}={value}' not in saved for key, value in choices.items()):
                raise ValueError('edit ~/.config/dot/profile to change saved overrides')
        else:
            seed(profile, ''.join(f'{key}={value}\n' for key, value in choices.items()))

    # Keep Git's conditional work identity when replacing an existing global config.
    # Ask Git for matching keys only; never copy credentials or the identity itself.
    work = local / 'work.gitconfig'
    config = home / '.gitconfig'
    if work.exists() or not config.is_file() or not (home / '.gitconfig-work').is_file():
        return
    result = subprocess.run(
        ['git', 'config', '--file', str(config), '--no-includes', '--null', '--name-only',
         '--get-regexp', r'^includeif\.gitdir:.*\.path$', r'^~/\.gitconfig-work$'],
        capture_output=True, text=True,
    )
    if result.returncode not in (0, 1):
        raise ValueError('cannot read Git work rules; check ~/.gitconfig before applying')
    if result.stdout:
        rules = (key[len('includeif.'):-len('.path')] for key in result.stdout.rstrip('\0').split('\0'))
        seed(work, ''.join(f'[includeIf {json.dumps(rule, ensure_ascii=False)}]\n\tpath = ~/.gitconfig-work\n'
                           for rule in rules))


def pull(root, dry_run, remaining):
    output.row('info', 'Git', 'would pull --ff-only; preview uses current checkout' if dry_run else 'pull --ff-only')
    if not dry_run:
        subprocess.run(['git', 'pull', '--ff-only'], cwd=root, check=True)
        # Restart with the pulled code and original scope, without pulling again.
        os.execv(root / 'dot', ['dot', *remaining])


def remote(host, dry_run):
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.@-]*', host):
        raise ValueError('expected an SSH host alias or user@host')
    output.row('info', host, 'sync from origin in ~/.dotfiles')
    if dry_run:
        return
    # Fixed remote script: never interpolate hostnames, local overrides or credentials.
    subprocess.run(['ssh', host, '''set -eu
if ! command -v git >/dev/null || ! command -v curl >/dev/null; then
    sudo_cmd=''
    if [ "$(id -u)" != 0 ]; then sudo_cmd='sudo -n'; fi
    $sudo_cmd apt-get update
    $sudo_cmd apt-get install -y git curl ca-certificates
fi
if [ ! -d "$HOME/.dotfiles/.git" ]; then
    git clone https://github.com/andyhite/dotfiles.git "$HOME/.dotfiles"
else
    git -C "$HOME/.dotfiles" pull --ff-only
fi
cd "$HOME/.dotfiles"
exec ./dot sync'''], check=True)
