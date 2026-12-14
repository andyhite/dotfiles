# fpath additions must land before compinit, and compinit must run before antidote loads
# plugins that hook into it. Tern's native completion also needs it: without `compinit` it
# leaves Tab alone.
#
# Provisioning generates `_<cmd>` files here for tools whose completions no package manager
# provides — tree-sitter — and for tools that only get them from Homebrew, so a Linux box ends
# up with the same coverage. It comes first on fpath deliberately: these files were generated
# by the exact binary that's installed, so they should win over a distro's stale copy.
fpath=("$HOME/.local/share/zsh/site-functions" $fpath)
autoload -Uz compinit
# -C trusts the existing dump instead of scanning fpath on every shell start, which is the
# difference between a ~15ms and a ~150ms startup. The tradeoff is that newly added
# completions are invisible until the dump is rebuilt, so provisioning deletes
# ~/.zcompdump* whenever it writes new ones.
compinit -C

# Plugin manager (antidote). A machine that got it from Homebrew keeps it under the brew
# prefix; take whichever exists — an unguarded source here would throw on every shell start.
_antidote=""
for _c in "$HOME/.antidote/antidote.zsh" \
          "${HOMEBREW_PREFIX:-/opt/homebrew}/opt/antidote/share/antidote/antidote.zsh" \
          /usr/local/opt/antidote/share/antidote/antidote.zsh \
          /usr/share/zsh-antidote/antidote.zsh; do
  [ -f "$_c" ] && { _antidote="$_c"; break; }
done
if [ -n "$_antidote" ]; then
  source "$_antidote"
  antidote load "$HOME/.zsh_plugins.txt"
else
  # stderr, so a missing plugin manager is visible in an interactive shell but never
  # pollutes stdout captured from editor/automation shells.
  echo "zshrc: antidote not found — install it to enable zsh plugins" >&2
fi
unset _antidote _c

# Carapace (multi-shell completion generator). Its matches feed Tern's native completion list
# like any other zsh completion. No line editor, no point installing completion widgets —
# same reasoning as the key-binding guard in 70-interactive.zsh.
if [[ -z $_no_zle ]] && command -v carapace >/dev/null 2>&1; then
  # A bridge means: for a command carapace has no native spec for, fall back to another
  # shell's completion spec instead of giving you nothing. Order is preference, first match
  # wins.
  export CARAPACE_BRIDGES='zsh,fish,bash,inshellisense'
  source <(carapace _carapace)
fi
# carapace ships no spec for tree-sitter — exactly the tool provisioning hand-generates a
# `_tree-sitter` file for above. The two mechanisms cover disjoint sets of commands; don't
# delete the generator step as redundant with this.
