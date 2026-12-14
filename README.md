# dotfiles

`dot` manages my Mac Studio, MacBook Pro and Linux development VMs. The machines share
zsh, Git, NvChad, OMP and most command-line tools. macOS adds desktop apps, fonts, Tern,
local DNS and HTTPS, and the Things MCP LaunchAgent.

## Set up a machine

Install Git and curl first. Macs need Homebrew. Linux provisioning uses apt and needs root
or passwordless sudo on a headless VM. Keep the checkout where it is after setup: links
point into it.

```sh
git clone https://github.com/andyhite/dotfiles.git ~/.dotfiles
cd ~/.dotfiles
./dot sync
```

`dot sync` installs uv if missing. The launcher uses uv to run Python 3.11+ with PyYAML.
It deploys the files, installs tools, configures zsh, and runs the editor, service and
pre-commit setup. On macOS, Tern provides the OMP executable. Linux installs it directly.
Sign in to GitHub separately, then rerun `./dot sync --tools` for extensions needing `gh` auth.

### Existing machine

Use the existing checkout. Install uv first if needed for a preview. All commands that
change the machine support `--dry-run`. Previews can populate uv's cache.

```sh
./dot layers
./dot sync --backup --dry-run
```

Review conflicts before running `./dot sync --backup`. Without `--backup`, conflicting
files stay put and the command exits nonzero; other files can still be deployed. With it,
originals move to `~/.local/state/dot/backups/` before replacement. An unmanaged regular
mise config is backed up alongside `~/.config/mise/config.toml` before takeover. Check the
backups for local edits you want to keep, particularly Tern and OMP settings.

Existing private seeds are never replaced. If the old `~/.gitconfig` contains a `gitdir:`
rule pointing to `~/.gitconfig-work`, dot preserves that rule in `~/.config/dot/work.gitconfig`
when the identity file exists and the rules file does not. The identity itself stays private.
Check the effective identity from a work checkout with `git config --get user.email`.

## Everyday commands

Run `./dot` in the checkout or `dot` via the installed `~/.local/bin/dot` link.

| Command | Use it to |
| --- | --- |
| `dot sync` | Deploy files, install and update tools, and configure services from this checkout |
| `dot sync --pull` | Fast-forward the checkout first, then sync |
| `dot sync --files` | Deploy configuration files only, without provisioning or restarting services |
| `dot sync --tools` | Install and update tools without reconciling unrelated files or services |
| `dot status` or `dot diff` | See pending file actions and conflicts without printing contents |
| `dot explain ~/.zshrc` | Find a file's source and deployment method |
| `dot explain git --target linux/vm` | Trace how a package gets its installer |
| `dot diff --between macos/desktop macos/laptop` | Compare two tracked profiles |
| `dot doctor` | Check files, package declarations and required tools |
| `dot packages` | List resolved packages, hiding private overrides |
| `dot capture tern` or `dot capture omp` | Bring an app's edits back into the checkout for review |
| `dot remote HOST` | Clone or update `~/.dotfiles` on a Linux VM over SSH and sync it |

Choose at most one of `--files` and `--tools`. Either works with `--pull`, `--backup` and
`--dry-run`. A preview never pulls; it shows what the current checkout would do.

Commit and push before updating another machine. Remote setup pulls from GitHub, not your
local working tree. It does not send local credentials or private files.

## Where changes go

`common/` is the shared layer. Each `_` directory adds a more specific layer: OS, device,
then computer name. For instance, `--target macos/laptop/travel` selects these paths:

```text
common/
common/_macos/
common/_macos/_laptop/
common/_macos/_laptop/_travel/
```

Missing layers are fine. Mac detection uses the internal battery and LocalHostName. Linux
defaults to `linux/vm` and the system hostname. `./dot sync --device laptop --host travel`
saves explicit overrides in `~/.config/dot/profile`. `--target` ignores local overrides.

Each layer can contain:

- `symlinks/` — paths relative to home. Edits are live. Later layers win for the same path.
  Neovim's `.config/nvim/` links as a whole so plugin updates write `lazy-lock.json` back
  into Git. Add shell fragments in `.config/zsh/zshrc.d/NN-name.zsh` for ordered loading.
- `copies/` — regular files for applications such as Tern that replace files on save. Capture
  requires a matching source baseline. Edit copies containing `{{ home }}` in Git instead:
  dot expands the placeholder at deployment, XML-escapes it in plists and refuses capture.
- `seeds/` — credential-free examples. Missing targets are created once with mode `0600`.
  Put secrets only in the resulting home files, never in this repository.
- `packages.yml` — package requirements and installation methods, merged by name.

## Packages

Declare a shared requirement once. For example, `git:` in `common/packages.yml` is resolved
by `git: brew` in `_macos/packages.yml` and `git: apt` in `_linux/packages.yml`. Shared
installers and version pins can be specified directly:

```yaml
fd: mise
node: {via: mise, version: '26.15.0'}
rg:
  via: mise
  id: ripgrep
  postInstall: [{zshCompletion: [rg, --generate, complete-zsh]}]
```

A child can override just `version`. Changing `via` drops installer-specific fields.
`tree: false` excludes a package without uninstalling it. Unresolved requirements fail
before provisioning. Edit the manifest, not the generated mise config.

`dot sync` and `dot sync --tools` refresh the resolved packages, including
agent plugins, skills and GitHub CLI extensions. They don't run a system-wide upgrade.
Mise upgrades only tools with no version or `latest`; change exact pins in the manifest.
For `via: installer`, supply an argument list such as `update: [pi, update, self]` to use a
native updater when installed. Without it, dot reruns the installer. `--dry-run` previews
the operations without contacting package managers.

## FileBrowser Quantum

`dot sync` installs Quantum via mise. It starts at login under launchd on macOS or a systemd
user service on Linux. Fresh machines serve only `~/Public` at `http://127.0.0.1:8380`.
Point your local Tailscale or Tailmux proxy at that loopback address. Syncing doesn't
publish the service, open a firewall port or change your tailnet.

On macOS, launchd runs the FileBrowser executable in mise's `latest` install directory,
not the shared mise shim. Run `dot sync` after upgrading to reload the service.

The private `~/.config/filebrowser-quantum/config.yaml` is created once. Existing shares,
databases and authentication settings stay local. Paths in the seed are relative to home.
On first start, find the generated `admin` password in the private
`~/.config/filebrowser-quantum/service.log` and change it at login.

On a VM without a systemd user session, launch manually from home:

```sh
cd ~
~/.local/share/mise/shims/filebrowser-quantum -c ~/.config/filebrowser-quantum/config.yaml
```

## SSH and agent settings

`~/.ssh/config` includes `~/.ssh/config.local` first. Put private hosts and overrides there.
Review existing rules before using `--backup`. Keep keys, known hosts and authorization
files outside Git. `ssh runpod-pod` requires a configured `runpodctl` and one running pod;
`ssh runpod-<name-or-id>` selects a specific pod. A changed host key requires review.

OMP shares the system-prompts and semantic-compression skills across platforms. Runpod and
Things MCP definitions are macOS-only. Claude and Codex start with portable preferences;
existing settings, trust decisions, credentials and app-managed hooks stay local.

## Private settings

| Home path | Purpose |
| --- | --- |
| `~/.zshrc.local` | Environment variables, aliases and secrets |
| `~/.config/dot/packages.yml` | Final package overrides for this machine |
| `~/.config/dot/work.gitconfig` | Conditional Git includes for work checkouts |
| `~/.gitconfig.local` | Final Git overrides and credentials |
| `~/.omp/agent/models.yml` | Private providers and credentials |
| `~/.omp/agent/config.local.yml` | Local model presets and role routing |
| `~/.config/caddy/Caddyfile.local` | Private site blocks |
| `~/.config/dnsmasq/dnsmasq.local.conf` | Private DNS records |
| `~/.dstack/server/config.yml` | Cloud provider configuration |

## Verification

`just check` runs shell syntax checks, Python tests, leakguard and gitleaks. `just smoke`
applies the files twice in a temporary home, checks status and verifies the resulting links,
copies and private seeds. CI runs smoke on both Linux and macOS. Neither command provisions
the host. See `AGENTS.md` for repository conventions.
