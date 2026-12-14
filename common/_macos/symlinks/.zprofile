# Login shells, including non-interactive ones (`ssh host cmd`) that never read zshrc.
# The setup lives in one fragment shared with interactive non-login shells.
[[ -r "$HOME/.config/zsh/zshrc.d/10-homebrew.zsh" ]] && source "$HOME/.config/zsh/zshrc.d/10-homebrew.zsh"
