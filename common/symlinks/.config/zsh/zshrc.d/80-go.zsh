# GOPATH default rather than `go env GOPATH` — that's a subprocess on every shell start for a
# value that's ~/go unless something already set it.
if command -v go >/dev/null 2>&1; then
  [ -n "${GOBIN:-}" ] && export PATH="$GOBIN:$PATH"
  export PATH="$PATH:${GOPATH:-$HOME/go}/bin"
fi
