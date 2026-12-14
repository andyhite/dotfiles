# Shell quality of life
setopt AUTO_CD                # typing a directory name cds into it
setopt EXTENDED_GLOB          # ~/^/# glob qualifiers

# Prompt / navigation. No prompt tool: Tern draws its own prompt (Settings → Prompt, any style
# but `imported`) over PS1. direnv is guarded inside its own init output and stays useful
# (per-directory env) in a scripted shell.
command -v direnv >/dev/null 2>&1 && eval "$(direnv hook zsh)"

# Key bindings. Nothing on Ctrl+R while testing Tern without a shell history search; `-r`
# drops zsh's built-in search. zsh-vi-mode binds viins Ctrl+R back to that search during its
# init on the first precmd — after every line of .zshrc — so the unbind reruns from
# zvm_after_init_commands, the plugin's supported hook for bindings that must outlive its
# keymap setup. vicmd keeps Ctrl+R as vi redo.
if [[ -z $_no_zle ]]; then
  _unbind_ctrl_r() { bindkey -M emacs -r '^R'; bindkey -M viins -r '^R' }
  _unbind_ctrl_r
  (( ${+zvm_after_init_commands} )) && zvm_after_init_commands+=(_unbind_ctrl_r)
fi
