import json
import os
import re
import subprocess
import tomllib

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

    # Preserve the old conditional identity without moving a work path into Git.
    work = local / 'work.gitconfig'
    old = home / '.config/chezmoi/chezmoi.toml'
    if old.is_file() and (home / '.gitconfig-work').is_file() and not work.exists():
        with old.open('rb') as source:
            try:
                directory = tomllib.load(source).get('data', {}).get('workGitDir')
            except tomllib.TOMLDecodeError:
                raise ValueError('cannot import work identity from chezmoi.toml') from None
        if directory:
            pattern = json.dumps('gitdir:' + directory, ensure_ascii=False)
            seed(work, f'[includeIf {pattern}]\n\tpath = ~/.gitconfig-work\n')


def update(root, dry_run):
    output.row('info', 'Git', 'pull --ff-only')
    if not dry_run:
        subprocess.run(['git', 'pull', '--ff-only'], cwd=root, check=True)
        # Use the newly pulled installer, not modules already imported by this process.
        os.execv(root / 'dot', ['dot', 'bootstrap'])


def remote(host, dry_run):
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.@-]*', host):
        raise ValueError('expected an SSH host alias or user@host')
    output.row('info', host, 'bootstrap from origin in ~/.dotfiles')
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
exec ./dot bootstrap'''], check=True)
