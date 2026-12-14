# Editor: nvim when it's installed, vim as the fallback. No $SSH_CONNECTION check: this file
# runs on whichever box the shell is on — including one you've SSH'd into — so probing for the
# binary already answers "does this machine have nvim?". `vim` is aliased alongside so muscle
# memory lands in the same editor.
if command -v nvim >/dev/null 2>&1; then
  export EDITOR='nvim'
  export VISUAL='nvim'
  alias vim='nvim'
else
  export EDITOR='vim'
  export VISUAL='vim'
fi

# History
HISTFILE="$HOME/.zsh_history"
HISTSIZE=50000
SAVEHIST=50000
setopt EXTENDED_HISTORY       # store timestamps
setopt INC_APPEND_HISTORY     # write as commands run, not just on exit
setopt SHARE_HISTORY          # share across concurrent sessions
setopt HIST_IGNORE_ALL_DUPS   # drop older duplicates, not just adjacent ones
setopt HIST_IGNORE_SPACE      # leading space = don't record
setopt HIST_REDUCE_BLANKS     # normalize whitespace before storing
setopt HIST_VERIFY            # expand history into the buffer, don't run it blind
# Agent-spawned shells (omp and Claude Code export AGENT/CLAUDECODE to everything they run,
# test harnesses driving real interactive zsh included) would otherwise flood the shared
# history with throwaway cd's and loops that SHARE_HISTORY then surfaces in every human pane.
[[ -n $AGENT || -n $CLAUDECODE ]] && unset HISTFILE
