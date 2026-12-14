# Non-login shells (and some terminals' defaults) don't always inherit /etc/paths.d, so
# brew-installed tools below would silently vanish. No-op if brew's already on PATH or isn't
# installed.
if ! command -v brew >/dev/null 2>&1; then
  for _brew in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$_brew" ]; then eval "$("$_brew" shellenv)"; break; fi
  done
  unset _brew
fi
