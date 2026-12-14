# dotfiles

I use `dot` to keep zsh, Git, Neovim and developer tools in sync across my Mac Studio,
MacBook Pro and Linux VMs.

[Setup](#setup) · [Commands](#commands) · [Layout](#layout) · [Local files](#local-files)

## Setup

Install Git and curl. On macOS, install [Homebrew](https://brew.sh/) too. Headless Linux
VMs need `apt` and either root access or passwordless `sudo`.

```sh
git clone https://github.com/andyhite/dotfiles.git ~/.dotfiles
cd ~/.dotfiles
```

- **New machine:** Run `./dot sync` to install `uv`, link files, install tools and set up
  services. Keep the checkout in place. Symlinks point into it.
- **Existing machine:** Install [uv](https://docs.astral.sh/uv/) if needed, then preview
  with `./dot sync --backup --dry-run`. Review conflicts before running `./dot sync --backup`.

> [!IMPORTANT]
> Without `--backup`, `dot` skips conflicting files but can still apply other changes.
> With `--backup`, it moves originals to `~/.local/state/dot/backups/` before replacing them.
> Look beside `~/.config/mise/config.toml` for backups of an unmanaged mise config.

**FileBrowser** serves only `~/Public` by default. Find the generated `admin` password in
`~/.config/filebrowser-quantum/service.log` and change it when you first
[sign in](http://127.0.0.1:8380).

## Commands

After setup, run `dot` from anywhere or `./dot` from the checkout.

| Command | What it does |
| --- | --- |
| `dot status` | Show pending file changes and conflicts |
| `dot sync` | Apply this checkout, update tools and configure services |
| `dot sync --pull` | Fast-forward the checkout before syncing |
| `dot sync --files` | Apply files only, without restarting services |
| `dot sync --tools` | Install or update tools only |
| `dot explain ~/.zshrc` | Show where a file comes from and how it gets installed |
| `dot doctor` | Check files, package declarations and required tools |
| `dot remote HOST` | Set up or update a Linux VM over SSH using pushed changes |

Add `--dry-run` to preview a sync. Previews use the current checkout, even with `--pull`.

## Layout

Edit the broadest layer that needs the change. More specific layers override shared
settings. Run `dot layers` to see which ones apply.

```text
common/                 Shared defaults
├── _linux/
│   └── _vm/
└── _macos/
    ├── _desktop/
    └── _laptop/
        └── _<host>/    Optional machine override
```

| In each layer | How to edit it |
| --- | --- |
| `symlinks/` | Edit in place. Changes take effect immediately. |
| `copies/` | Run `dot capture tern` or `dot capture omp` and review the diff. |
| `seeds/` | Commit examples only. `dot` never overwrites an existing home file. |
| `packages.yml` | Edit package names, installers and versions here, not in generated files. |

Edit copies containing `{{ home }}` in the checkout. `dot` expands the path during sync
and won't capture those files.

## Local files

Keep credentials, hostnames and machine-specific overrides outside Git.

| Setting | Local file |
| --- | --- |
| Shell | `~/.zshrc.local` |
| SSH hosts | `~/.ssh/config.local` |
| Git | `~/.config/dot/work.gitconfig`, `~/.gitconfig.local` |
| Packages | `~/.config/dot/packages.yml` |
| OMP providers and routing | `~/.omp/agent/models.yml`, `~/.omp/agent/config.local.yml` |
| Sites | `~/.config/caddy/Caddyfile.local` |
| DNS | `~/.config/dnsmasq/dnsmasq.local.conf` |
| Cloud providers | `~/.dstack/server/config.yml` |

## Checks

Run `just check` for shell checks, tests and secret scans. Run `just smoke` to apply files
twice in a temporary home and verify the result. Neither provisions the host.
