# Terminal capability. No line editor, no interactive layer: that's the case whenever TERM
# is `dumb` (zsh force-disables the `zle` option outright) or stdin isn't a terminal — an
# editor's shell mode, a `zsh -ic` from a script, a coding agent shelling out. In those shells
# the prompt and key bindings aren't just useless, they're noisy: key-binding scripts fail
# restoring their saved options with `can't change option: zle`, printed ahead of the output
# the caller actually wanted.
#
# Everything else still runs: PATH, mise, completions, aliases, tool hooks. Only the
# interactive layer is skipped, keyed off this flag (read by the fragments below).
if [[ "$TERM" == dumb || ! -o interactive || ! -t 0 ]]; then
  _no_zle=1
  PS1='%# '
fi

# Fragments, in name order (zsh sorts the glob). Shared and platform fragments land in the
# same directory; the number prefix is the load order, so a machine-private fragment can slot
# anywhere. They all run before ~/.zshrc.local so that file can override what they set.
for _f in "$HOME"/.config/zsh/zshrc.d/*.zsh(N); do
  source "$_f"
done
unset _f

# ── Machine-local secrets/overrides — never committed ───────────────────────
# Sourced before the PNPM/bun block below so it can set inputs that block reads (PNPM_HOME).
[ -f "$HOME/.zshrc.local" ] && source "$HOME/.zshrc.local"

# omp's own per-machine overlay is separate from the block above: ~/.omp/agent/config.local.yml
# is seeded once on every machine (never committed), so a machine can add its own model
# presets, or override modelRoles, on top of the shared ~/.omp/agent/config.yml without
# editing it. Guard on existence rather than exporting unconditionally — PI_CONFIG_FILES
# pointing at a missing file is a hard error for omp, not a silent skip.
[ -f "$HOME/.omp/agent/config.local.yml" ] && export PI_CONFIG_FILES="$HOME/.omp/agent/config.local.yml"

# ── Node / pnpm / bun ────────────────────────────────────────────────────────
if [ -z "${PNPM_HOME:-}" ]; then
  case "$(uname -s)" in
    Darwin) PNPM_HOME="$HOME/Library/pnpm" ;;
    *)      PNPM_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/pnpm" ;;
  esac
fi
if [ -d "$PNPM_HOME" ]; then
  export PNPM_HOME
  case ":$PATH:" in *":$PNPM_HOME:"*) ;; *) export PATH="$PNPM_HOME:$PATH" ;; esac
else
  unset PNPM_HOME
fi

[ -s "$HOME/.bun/_bun" ] && source "$HOME/.bun/_bun"
if [ -d "$HOME/.bun/bin" ]; then
  export BUN_INSTALL="$HOME/.bun"
  export PATH="$BUN_INSTALL/bin:$PATH"
fi

unset _no_zle
