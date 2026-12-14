# Homebrew, OrbStack, ~/.local/bin. Sourced by ~/.zprofile (login shells) and by zshrc
# (interactive shells), so non-login terminals get the same setup. Runs once per shell: a login
# interactive shell would otherwise do it twice.
[[ -n "$_mac_env_done" ]] && return
_mac_env_done=1

# /etc/zprofile's path_helper doesn't know about brew, and non-login shells skip it entirely.
# Absent brew is a no-op.
for _brew in /opt/homebrew/bin/brew /usr/local/bin/brew; do
  if [[ -x "$_brew" ]]; then eval "$("$_brew" shellenv zsh)"; break; fi
done
unset _brew

# OrbStack: command-line tools and integration. Absent is a no-op.
[[ -r "$HOME/.orbstack/shell/init.zsh" ]] && source "$HOME/.orbstack/shell/init.zsh" 2>/dev/null

# Last, so it stays in front of brew and OrbStack (path is unique-keyed, see .zshenv).
typeset -U path
path=("$HOME/.local/bin" $path)
