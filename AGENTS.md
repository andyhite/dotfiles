# Working on dotfiles

<system-conventions>
RFC 2119 applies to MUST, REQUIRED, SHOULD, RECOMMENDED, MAY, OPTIONAL. `NEVER` and `AVOID`
MUST be interpreted as aliases for `MUST NOT` and `SHOULD NOT` respectively.
</system-conventions>

<critical>
- `./dot` manages the machine from `common/`. Symlink sources can be live immediately.
- NEVER apply, install, capture, bootstrap or update a real machine without user approval.
  Use `--dry-run` for previews. Remote setup pulls pushed changes, not the working tree.
- NEVER commit secrets, work identifiers, private hostnames or SSH connection settings.
- MUST run `just check` and `just smoke` before yielding a change.
</critical>

## Choosing a layer

Use the broadest layer where the change belongs. `./dot layers` shows the active paths.
`common/` → `_macos/` or `_linux/` → `_desktop/`, `_laptop/` or `_vm/` → `_<hostname>/`.
Missing directories are intentional. CLI targets omit underscores, e.g. `linux/vm`.

- `symlinks/`: default for shared configs. Mirror home paths including leading dots.
  Neovim links as one directory so `:Lazy sync` updates the tracked lockfile.
- `copies/`: use for programs that replace files on save, including Tern and OMP.
  `./dot capture tern` and `./dot capture omp` import edits. Review them before committing.
  Copies containing `{{ home }}` expand on apply and MUST be edited in the repository.
- `seeds/`: safe examples only. Real values belong in the private home copies. NEVER
  overwrite existing seeds, print their contents or convert them to links or copies.

Prefer native include mechanisms for local changes. Git reads conditional rules from
`~/.config/dot/work.gitconfig` before `~/.gitconfig.local`. Zsh loads `~/.zshrc.local`
after the ordered fragments. Keep OMP providers in `~/.omp/agent/models.yml` and local
model routing in `~/.omp/agent/config.local.yml`, loaded through `PI_CONFIG_FILES`.

## Packages

- Edit the relevant layer's `packages.yml`, not the generated mise config or Brewfile.
- Check `mise registry | awk '$1=="<tool>"'` first for CLIs. Prefer `tool: mise` when
  available. Use `id` when the installer's package name differs from the command.
- Different installers per OS? Declare `tool:` in common and resolve it in both OS layers.
  `false` excludes an inherited package. Changing `via` clears installer-specific fields.
- Keep completion argv on the package under `postInstall`. Prefix non-executables with
  `gh/`, `omp/` or `skill/`. Keep private overrides in `~/.config/dot/packages.yml`.
- On macOS, Tern owns OMP. Linux installs it from upstream.

## Checks and commits

`Justfile` defines checks; CI calls its recipes. Give each recipe a `[doc("...")]` line.
`just check` runs shell checks, tests, leakguard and gitleaks. `just smoke` exercises the
real CLI twice against a temporary home. NEVER run provisioning against the live machine
as a substitute. Keep `./dot` and the test runner's Python and PyYAML requirements aligned.

Comment non-obvious settings with the failure they prevent. Wrap prose at 95 columns.
Use `git --no-pager` or `GIT_PAGER=cat` for noninteractive Git commands to avoid blocking
on a pager. Bootstrap installs pre-commit hooks. Fix findings; NEVER use `--no-verify`.

Conventional Commits: lowercase imperative, no trailing period, under 100 characters.
Use `type(scope): description`; omit scope for repo-wide changes. Types: `feat`, `fix`,
`docs`, `style`, `refactor`, `test`, `ci`, `chore`, `revert`. Scope by tool or config area.
Add a body only when the reasoning is worth recording. Changes normally land directly on
`main`; branch names use short verb-led kebab-case without type prefixes or issue numbers.
