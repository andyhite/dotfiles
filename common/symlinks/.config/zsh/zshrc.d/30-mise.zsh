# Version manager. One binary with no per-tool `plugin add`, and it activates by rewriting
# PATH on each prompt instead of installing shims — so a version change takes effect in the
# shell you're standing in, with no `reshim` step.
#
# Pins live in ~/.config/mise/config.toml. mise walks parent directories to find config, so
# that file is the default for everything under $HOME while a project's own mise.toml still
# wins inside it.
command -v mise >/dev/null 2>&1 && eval "$(mise activate zsh)"
