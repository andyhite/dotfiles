# dotfiles

Shell and terminal config, synced between my Mac (Tern) and remote dev VMs. GitHub Dark
Default theme everywhere, zsh with antidote, Tern's native prompt, NvChad for editing.

Applied with [chezmoi](https://chezmoi.io) and [mise](https://mise.jdx.dev). See
`AGENTS.md` for how to change things here.

## Contents

- [Layered dotfiles](#layered-dotfiles)
- [What's in here](#whats-in-here)
- [Bootstrap a new machine](#bootstrap-a-new-machine)
- [Making changes](#making-changes)

## Layered dotfiles

`./dot` is the alternative to chezmoi. Use one manager per machine. The inventory below
describes the original `home/` tree; `dot` reads `common/` instead. Only Neovim's existing
`linked/nvim` tree is shared. Keep the checkout in a permanent location.

```sh
./dot layers
./dot explain git --target linux/vm
./dot explain ~/.zshrc
./dot diff --between macos/desktop macos/laptop
./dot bootstrap --backup --dry-run
```

For a fresh machine, clone this repo with Git and run `./dot bootstrap` from the checkout.
Have curl and either Homebrew (Mac) or apt with root/passwordless sudo (Linux). Bootstrap
installs uv if missing; previews need uv already installed. uv supplies Python and PyYAML.
Dry runs can populate uv's cache but don't deploy files or provision the machine.

On a machine already using chezmoi, review the preview first. `--backup` moves conflicts
into `~/.local/state/dot/backups/` before replacing them. Without it, conflicts stay put
and the command returns nonzero. Review local changes, especially OMP and Tern, before
switching. Bootstrap imports the old work checkout rule into `~/.config/dot/work.gitconfig`
once, leaving `.gitconfig-work` and all private overrides in place.

### Where changes go

Start in `common/`. An underscore marks a child layer: OS, then device type, then computer
name. Leave the underscores out of CLI targets. For example, `macos/laptop/travel` maps to
`common/_macos/_laptop/_travel/`. Missing directories are fine.

Mac detection uses the internal battery and LocalHostName. Linux defaults to `vm` and
the system hostname. Override either at bootstrap with `--device` or `--host`;
explicit choices persist in `~/.config/dot/profile`. `--target OS/device[/name]` inspects
only tracked layers, never the current machine's private overrides.

- `symlinks/`: mirror home paths, linked individually. Later layers win for the same path.
  For additive shell settings use `.config/zsh/zshrc.d/NN-name.zsh` in any layer.
- `copies/`: managed copies. `dot capture tern` or `dot capture omp` brings an edit back
  into the repo if the source hasn't changed since deployment. Review before committing.
  Copies containing `{{ home }}` expand it to the destination home (XML-escaped in plists).
  Edit those in the repo instead: capture refuses them rather than write a local path here.
- `seeds/`: credential-free examples. Missing files are created privately (0600) once.
  Put secrets only in the home copies, never here. Native includes load `.zshrc.local`,
  `.gitconfig.local`, OMP's `config.local.yml` and local server config.
- `packages.yml`: a mapping at any layer, with `~/.config/dot/packages.yml` applied last.
  `git:` declares a requirement; `git: brew` or `git: apt` resolves it. A mapping like
  `node: {version: '26.15.0'}` inherits other fields. Changing `via` drops installer-specific
  fields. `tree: false` excludes a package without uninstalling it. Unresolved entries fail
  before provisioning. Keep credentials out of installer arguments.

### Everyday commands

`dot status` and `dot diff` report file actions without showing contents. `dot apply`
reconciles files only. `dot packages` shows the package selection, `dot install` provisions
it independently, and `dot doctor` checks files and prerequisites. `dot update` pulls
fast-forward only and runs bootstrap again. `dot remote HOST` does the same over SSH in
`~/.dotfiles` on a Linux VM, cloning from GitHub on first use. Push changes first.
All modifying commands accept `--dry-run`. `just dot-check` exercises the new manager in
temporary homes without installing packages.

## What's in here

### Shell & prompt

| Path | Target | What it is |
| --- | --- | --- |
| `home/dot_zshrc` | `~/.zshrc` | zsh config: completion, antidote plugin load, history, aliases, tool init hooks |
| `home/dot_zshenv` | `~/.zshenv` | `PATH` setup read by every zsh invocation |
| `home/dot_zsh_plugins.txt` | `~/.zsh_plugins.txt` | antidote's plugin list (zsh-autosuggestions, zsh-syntax-highlighting, zsh-vi-mode) |
| `home/create_private_dot_zshrc.local` | `~/.zshrc.local` (created once, mode 0600) | machine-local secrets — never committed |

### Terminal & workspace

| Path | Target | What it is |
| --- | --- | --- |
| `home/private_Library/Application Support/Tern/settings.json` | `~/Library/Application Support/Tern/settings.json` (macOS) | [Tern](https://stencil.so/tern) terminal settings; copied, not linked — Tern saves by replacing the file, which turns a symlink into a plain file. After changing a setting in Tern's UI, `chezmoi re-add` it. `private_` keeps `~/Library` at macOS's 0700 instead of chmodding it 0755 |
| `home/dot_config/caddy/Caddyfile` | `~/.config/caddy/Caddyfile` (macOS only) | base Caddyfile |
| `home/dot_config/caddy/create_private_Caddyfile.local` | `~/.config/caddy/Caddyfile.local` (created once, mode 0600) | machine-local site blocks, never committed |
| `home/dot_config/dnsmasq/dnsmasq.conf.tmpl` | `~/.config/dnsmasq/dnsmasq.conf` (macOS only) | base dnsmasq config |
| `home/dot_config/dnsmasq/create_private_dnsmasq.local.conf` | `~/.config/dnsmasq/dnsmasq.local.conf` (created once, mode 0600) | machine-local wildcard-domain records, never committed |

### Editor

| Path | Target | What it is |
| --- | --- | --- |
| `home/dot_config/symlink_nvim.tmpl` | `~/.config/nvim` → `linked/nvim` | [NvChad](https://nvchad.com) config, including `lazy-lock.json` |
| `home/dot_config/zed/settings.json` | `~/.config/zed/settings.json` | Zed editor settings |

### Git

| Path | Target | What it is |
| --- | --- | --- |
| `home/dot_gitconfig.tmpl` | `~/.gitconfig` | git identity, LFS/xet filters, rebase-first defaults |
| `home/create_private_dot_gitconfig.local` | `~/.gitconfig.local` (created once, mode 0600) | work identity, private-registry credentials |
| `home/create_private_dot_gitconfig-work.tmpl` | `~/.gitconfig-work` (created once, mode 0600; skipped when `workGitDir` is blank) | work git `[user] name`/`email` |
| `home/dot_config/git/ignore` | `~/.config/git/ignore` | global gitignore |
| `home/dot_config/gh/config.yml` | `~/.config/gh/config.yml` | gh CLI defaults and aliases |

### Agents & orchestration

| Path | Target | What it is |
| --- | --- | --- |
| `home/dot_omp/private_agent/private_config.yml` | `~/.omp/agent/config.yml` | [omp](https://omp.sh) coding agent settings; `private_` matches the 0600 omp saves it with, so it doesn't show as drift |
| `home/dot_omp/private_agent/i-have-adhd.json` | `~/.omp/agent/i-have-adhd.json` | `alwaysOn`/`hideStatus` for the `i-have-adhd` omp plugin (ADHD-friendly output style, installed via `packages.yaml`); `hideStatus` drops its line under the composer |
| `home/dot_config/ponytail/config.json` | `~/.config/ponytail/config.json` | `hideStatus: true` drops the ponytail plugin's line under the composer; the mode stays active |
| `home/dot_omp/private_agent/AGENTS.md` | `~/.omp/agent/AGENTS.md` | omp's global context file |
| `home/dot_omp/private_agent/create_private_models.yml` | `~/.omp/agent/models.yml` (created once, mode 0600) | credentials and custom provider ids |
| `home/dot_omp/private_agent/create_private_config.local.yml` | `~/.omp/agent/config.local.yml` (created once, mode 0600) | machine-local `modelPresets` and `modelRoles` overlay |
| `home/dot_dstack/server/create_private_config.yml` | `~/.dstack/server/config.yml` (created once, mode 0600, macOS) | [dstack](https://dstack.ai) GPU-cloud orchestrator config; the server is started by hand, not at login |
| `home/dot_local/bin/executable_tailscale` | `~/.local/bin/tailscale` | PATH shim for the Mac App Store build of Tailscale |

### Repo scripts, checks & docs

| Path | Target | What it is |
| --- | --- | --- |
| `home/.chezmoidata/packages.yaml` | not applied | the one manifest for every installable thing |
| `home/dot_config/mise/config.toml.tmpl` | `~/.config/mise/config.toml` | mise's global tool-version config |
| `home/.chezmoiscripts/*.sh.tmpl` | not applied | provisioning scripts, run in numbered order — see below |
| `home/.chezmoitemplates/output.sh.tmpl` | not applied | shared output helpers used by the provisioning scripts |
| `home/.chezmoi.toml.tmpl` | `~/.config/chezmoi/chezmoi.toml` | sets `sourceDir`, prompts `workName`/`workEmail`/`workGitDir` once |
| `home/.chezmoiignore` | not applied | OS-conditional exclusions |
| `home/.chezmoiexternal.toml` | not applied | antidote's git-repo clone |
| `Justfile` | not applied | every check — see [Making changes](#making-changes) |
| `.pre-commit-config.yaml` | not applied | gitleaks plus the local `just leakguard` hook |
| `.markdownlint.yaml` | not applied | shared markdown lint rules |

## Bootstrap a new machine

```sh
brew install chezmoi                 # macOS, with Homebrew already present
# or, on Linux:
sh -c "$(curl -fsLS get.chezmoi.io)" -- -b ~/.local/bin

chezmoi init --apply https://github.com/andyhite/dotfiles.git
```

`chezmoi apply` is safe to re-run any time: it installs what's missing and updates what's
already there. `home/.chezmoidata/packages.yaml` is the manifest for every installable
thing — CLI tools, language runtimes, Homebrew casks, apt packages, uv tools, omp
plugins, gh extensions, cross-agent skills. See `AGENTS.md` for how to add an entry.

Removing a skill from the manifest prevents future installs but does not uninstall its
existing copy. Also run `mise exec -- npx --yes skills remove <skill-name> --global --yes`
to remove the shared skill and its agent links.

On macOS, Tern owns the OMP executable and this repo owns only OMP configuration, plugins,
and skills; a Mac that had the old repo-installed binary should delete `~/.local/bin/omp`
(leave `~/.omp`). Linux has no Tern, so `packages.yaml` installs omp from upstream there.

Twelve scripts under `home/.chezmoiscripts/` run in numbered order:

| Script | Platform | What it does |
| --- | --- | --- |
| `run_onchange_before_05-apt.sh.tmpl` | linux | `apt-get update` + install per `via: apt` entry |
| `run_onchange_before_06-homebrew.sh.tmpl` | darwin | fails with install instructions if `brew` isn't on `PATH` |
| `run_onchange_before_10-mise.sh.tmpl` | both | installs mise itself if missing |
| `run_onchange_after_20-brew-bundle.sh.tmpl` | darwin | `brew bundle` against every `via: brew`/`via: cask` entry |
| `run_onchange_after_25-login-shell.sh.tmpl` | both | makes zsh the login shell (Homebrew's on macOS, apt's on Linux) |
| `run_onchange_after_30-mise-install.sh.tmpl` | both | `mise install --yes` for every `via: mise` entry |
| `run_onchange_after_35-uv-tools.sh.tmpl` | both | installs/upgrades every `via: uv` entry |
| `run_once_after_40-installers.sh.tmpl` | both | installs every `via: installer` entry |
| `run_onchange_after_50-completions.sh.tmpl` | both | generates zsh completions for tools carapace doesn't cover |
| `run_onchange_after_60-agents.sh.tmpl` | both | installs `via: omp`/`via: gh`/`via: skill` entries |
| `run_onchange_after_80-nvchad.sh.tmpl` | both | restores the NvChad plugin lockfile if it changed |
| `run_onchange_after_90-repo-hooks.sh.tmpl` | both | `pre-commit install` in this repo |

```sh
just remote <host>
```

applies this repo's chezmoi state on a remote host over ssh.

## Making changes

Editing under `home/` does **not** change the live machine — chezmoi copies on apply.
`linked/` is live-symlinked into `$HOME`, so editing it changes the running config
immediately. See `AGENTS.md` for the edit loop. Commit and push, then
`chezmoi update --apply` (or `just remote <host>`) on the other machine.

`Justfile` is the single source of truth for checks; CI just calls its recipes.

| Recipe | What it catches |
| --- | --- |
| `just data` | `packages.yaml` parses and every entry is well-formed |
| `just templates` | every `*.tmpl` under `home/` renders for both platforms |
| `just scripts` | every provisioning script renders and passes shellcheck |
| `just zsh-syntax` | `zsh -n` on the zsh config files |
| `just leakguard` | work identifiers in tracked content |
| `just gitleaks` | token-shaped secrets in a `git archive HEAD` export |
| `just brewfile` | prints the Brewfile the brew-bundle script would generate |
| `just dot-check` | `./dot` lints, and its tests deploy into temporary homes |
| `just check` | `data`, `templates`, `scripts`, `zsh-syntax`, `dot-check`, `leakguard`, `gitleaks` |
| `just smoke` | applies the whole tree twice into a throwaway destination |
| `just remote <host>` | applies this repo's chezmoi state on a remote host |
