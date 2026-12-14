# Single source of truth for the checks ci.yml runs. Recipes assume their
# dependencies (uv, shellcheck, zsh, gitleaks) are already on PATH and install
# nothing. Multi-line recipes are shebang scripts so control flow carries across
# lines.
set shell := ["bash", "-euo", "pipefail", "-c"]

[doc("List every runnable recipe")]
default:
    @just --list

# Test interpreter and PyYAML match the last line of ./dot — bump together.
[doc("Shellcheck ./dot, zsh-syntax common/, run the unit tests")]
dot-check:
    #!/usr/bin/env bash
    set -euo pipefail
    shellcheck dot common/symlinks/.local/bin/runpod-ssh-proxy
    while IFS= read -r -d '' f; do zsh -n "$f"; done \
      < <(find common \( -name '*.zsh' -o -name '.zshrc*' -o -name '.zshenv' -o -name '.zprofile' \) -type f -print0)
    uv run --no-project --python '>=3.11' --with 'PyYAML==6.0.3' python -B -m unittest discover -b -s tests

[doc("Reject work identifiers and ssh_connections in committed content")]
leakguard:
    #!/usr/bin/env bash
    set -euo pipefail
    pattern='circ''uit|andyhite''-fab|mole''cula|OXY''GEN|"ssh_connections"[[:space:]]*:'
    if git grep -nIi -E "$pattern" -- . \
        ':!Justfile'; then
      echo "::error::work identifier or ssh_connections block found in committed content — see the matches above"
      exit 1
    fi
    echo "ok  no work identifiers committed"

# Scans a `git archive HEAD` export, not the working tree, so gitignored live
# files never produce findings and the scan covers exactly what the commit ships.
[doc("Scan committed content for token-shaped secrets with gitleaks")]
gitleaks:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT
    git archive HEAD | tar -x -C "$tmp"
    gitleaks dir "$tmp" --no-banner --redact
    echo "ok  no token-shaped secrets in committed content"

# Not part of `check`: it rewrites files, and `check` only reports.
[doc("Auto-fix markdown lint issues across the repo")]
fix-md:
    markdownlint-cli2 --fix "**/*.md"

[doc("Every check fast enough to run on every commit")]
check: dot-check leakguard gitleaks

# Real ./dot into a throwaway HOME: nothing touches the live home and ./dot
# apply installs no packages. uv's cache and Python dir are pinned to the real
# ones first so the temp HOME doesn't trigger a fresh download.
[doc("Apply ./dot twice into a temporary HOME, then status and target shapes")]
smoke:
    #!/usr/bin/env bash
    set -euo pipefail
    root="$(pwd -P)"
    export UV_CACHE_DIR="${UV_CACHE_DIR:-$(uv cache dir)}"
    export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$(uv python dir)}"
    h="$(mktemp -d)"
    trap 'rm -rf "$h"' EXIT
    export HOME="$h"
    ./dot apply
    ./dot apply
    ./dot status

    link() { test -L "$h/$1" || { echo "fail  $1 is not a symlink" >&2; exit 1; }; }
    real() { test -f "$h/$1" && test ! -L "$h/$1" || { echo "fail  $1 is not a real file" >&2; exit 1; }; }
    absent() { test ! -e "$h/$1" || { echo "fail  $1 should not exist" >&2; exit 1; }; }

    # Neovim: the whole directory is one link into the checkout.
    link .config/nvim
    test "$(readlink "$h/.config/nvim")" = "$root/common/symlinks/.config/nvim"
    test -f "$h/.config/nvim/init.lua"
    link .local/bin/dot
    test "$(readlink "$h/.local/bin/dot")" = "$root/dot"
    link .zshrc
    link .zshenv
    link .gitconfig
    link .config/git/ignore
    # Seeds and the private omp config stay machine-local real files.
    real .zshrc.local
    real .gitconfig.local
    real .config/dot/packages.yml
    real .omp/agent/config.yml
    real .omp/agent/config.local.yml
    real .omp/agent/models.yml
    real .config/filebrowser-quantum/config.yaml
    real .ssh/config.local
    link .ssh/config

    if [ "$(uname -s)" = Darwin ]; then
      link .config/zed/settings.json
      link .zprofile
      real .omp/agent/mcp.json
      real Library/LaunchAgents/com.andyhite.filebrowser-quantum.plist
      real "Library/Application Support/Tern/settings.json"
      real Library/LaunchAgents/com.andyhite.things-mcp.plist
      real .dstack/server/config.yml
      real .config/caddy/Caddyfile
    else
      real .config/systemd/user/filebrowser-quantum.service
      absent .omp/agent/mcp.json
      absent Library
      absent .dstack
      absent .config/zed
    fi
    echo "ok  idempotent apply, status clean, target shapes correct"

[doc("Apply this repo's dotfiles onto the real machine (files only)")]
apply:
    ./dot apply

[doc("Bootstrap a Linux VM over SSH from origin")]
remote host:
    ./dot remote {{quote(host)}}
