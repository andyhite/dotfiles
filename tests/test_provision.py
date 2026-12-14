import tempfile
import unittest
from pathlib import Path

from lib import provision as p


class Fake:
    def __init__(self, responses=None):
        self.calls, self.responses = [], responses or {}

    def __call__(self, argv, env, input=None, cwd=None):
        self.calls.append(argv)
        return self.responses.get(tuple(argv[:3]), self.responses.get(tuple(argv[:2]), (0, "")))


def make(tmp, runner=None, dry=False, os_name="linux", which=lambda n: None):
    home = Path(tmp) / "home"
    home.mkdir(exist_ok=True)
    return p.Ctx(Path(tmp), home, os_name, dry, p._env(home, os_name, {"PATH": "/usr/bin"}), runner or Fake(), which)


PK = {"node": {"via": "mise", "version": "26.1.0"}, "rg": {"via": "mise", "id": "ripgrep"},
      "cf": {"via": "mise", "id": "npm:cf"}, "zsh": {"via": "apt"},
      "mise": {"via": "installer", "url": "https://m.example", "shell": "sh"}}


class MiseConfig(unittest.TestCase):
    def test_fresh_write_and_idempotent(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t)
            self.assertTrue(p.sync_mise_config(c, PK))
            f = c.home / ".config/mise/config.toml"
            text = f.read_text()
            self.assertIn('"ripgrep" = "latest"', text)
            self.assertIn('"node" = "26.1.0"', text)
            self.assertNotIn("zsh", text)
            m = f.stat().st_mtime_ns
            p.sync_mise_config(c, PK)
            self.assertEqual(f.stat().st_mtime_ns, m)
            self.assertEqual(list(f.parent.iterdir()), [f])

    def test_unmanaged_untouched(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t)
            f = c.home / ".config/mise/config.toml"
            f.parent.mkdir(parents=True)
            f.write_text("[tools]\nfoo = 'x'\n")
            self.assertFalse(p.sync_mise_config(c, PK))
            self.assertEqual(f.read_text(), "[tools]\nfoo = 'x'\n")

    def test_drift_backed_up_then_replaced(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t)
            p.sync_mise_config(c, PK)
            f = c.home / ".config/mise/config.toml"
            f.write_text(f.read_text() + 'extra = "1"\n')
            p.sync_mise_config(c, {"rg": {"via": "mise"}})
            backups = [x for x in f.parent.iterdir() if "dot-backup" in x.name]
            self.assertEqual(len(backups), 1)
            self.assertIn("extra", backups[0].read_text())
            self.assertNotIn("extra", f.read_text())

    def test_explicit_backup_preserves_unmanaged_config(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t)
            f = c.home / ".config/mise/config.toml"
            f.parent.mkdir(parents=True)
            f.write_text("[tools]\ncustom = '1'\n")
            self.assertTrue(p.sync_mise_config(c, PK, backup_unmanaged=True))
            self.assertTrue(f.read_text().startswith(p.MISE_MARK))
            saved, = f.parent.glob("config.toml.dot-backup-*")
            self.assertEqual(saved.read_text(), "[tools]\ncustom = '1'\n")

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t, dry=True)
            p.sync_mise_config(c, PK)
            self.assertFalse((c.home / ".config").exists())


class Steps(unittest.TestCase):
    def test_env_strips_uv_venv(self):
        home = Path("/h")
        e = p._env(home, "linux", {"PATH": "/v/bin:/usr/bin", "VIRTUAL_ENV": "/v", "PYTHONHOME": "/x"})
        self.assertNotIn("VIRTUAL_ENV", e)
        self.assertNotIn("/v/bin", e["PATH"].split(":"))
        self.assertTrue(e["PATH"].startswith("/h/.local/bin:/h/.local/share/mise/shims"))
        self.assertEqual(e["DEBIAN_FRONTEND"], "noninteractive")

    def test_uv_refreshes_manifest_requirements_with_extras(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            c = make(t, f, which=lambda n: "/bin/" + n)
            p._uv(c, {"hf": {"via": "uv", "id": "huggingface-hub"},
                      "dstack": {"via": "uv", "id": "dstack[server]"}})
            self.assertEqual(f.calls, [
                ["uv", "tool", "install", "--upgrade", "huggingface-hub"],
                ["uv", "tool", "install", "--upgrade", "dstack[server]"],
            ])

    def test_dry_run_runs_no_commands(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            fails = p.install(t, Path(t) / "h", "linux", PK, dry_run=True, runner=f, which=lambda n: None)
            self.assertEqual(fails, [])
            self.assertEqual(f.calls, [])
            self.assertFalse((Path(t) / "h" / ".config").exists())

    def test_apt_updates_then_installs_listed_ids_even_if_installed(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            p._apt(make(t, f), {"zsh": {"via": "apt"}, "g": {"via": "apt", "id": "git"}})
            self.assertIn("update", f.calls[0])
            installed = [x for c in f.calls if "install" in c for x in c]
            self.assertTrue({"zsh", "git"} <= set(installed))
            self.assertFalse(any("upgrade" in c or "dist-upgrade" in c for c in f.calls))

    def test_bundle_upgrades_only_generated_brewfile(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            p._bundle(make(t, f, os_name="macos"), {"a": {"via": "brew"}})
            cmd = next(c for c in f.calls if c[:3] == ["brew", "bundle", "install"])
            self.assertIn("--upgrade", cmd)
            self.assertNotIn("--no-upgrade", cmd)
            self.assertIn("--file", cmd)
            self.assertFalse(any(c[:2] == ["brew", "upgrade"] for c in f.calls))

    def test_mise_upgrades_only_floating_ids(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            pk = {"node": {"via": "mise", "version": "26.1.0"}, "rg": {"via": "mise", "id": "ripgrep"},
                  "cf": {"via": "mise", "id": "npm:cf", "version": "latest"}}
            p._mise_install(make(t, f, which=lambda n: "/bin/" + n), pk)
            ups = [c for c in f.calls if c[:2] == ["mise", "upgrade"]]
            self.assertEqual(len(ups), 1)
            self.assertIn("--yes", ups[0])
            self.assertIn("--no-prune", ups[0])
            self.assertEqual(sorted(a for a in ups[0][2:] if not a.startswith("--")), ["npm:cf", "ripgrep"])

    def test_mise_skips_upgrade_when_all_pinned(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            p._mise_install(make(t, f, which=lambda n: "/bin/" + n), {"node": {"via": "mise", "version": "26.1.0"}})
            self.assertFalse(any(c[:2] == ["mise", "upgrade"] for c in f.calls))

    def test_uv_upgrade_failure_is_recorded(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake({("uv", "tool", "install"): (1, "")})
            c = make(t, f, which=lambda n: "/bin/" + n)
            p._uv(c, {"x": {"via": "uv", "id": "x[server]"}})
            self.assertTrue(c.fails)

    def test_installer_update_runs_for_installed_and_failure_recorded(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            c = make(t, f, which=lambda n: "/bin/" + n)
            p._installers(c, {"pi": {"via": "installer", "url": "https://x", "shell": "sh", "update": ["pi", "update", "self"]}})
            self.assertIn(["pi", "update", "self"], f.calls)
            self.assertFalse(any(x[0] == "curl" for x in f.calls))
            f = Fake({("pi", "update", "self"): (1, "")})
            c = make(t, f, which=lambda n: "/bin/" + n)
            p._installers(c, {"pi": {"via": "installer", "url": "https://x", "shell": "sh", "update": ["pi", "update", "self"]}})
            self.assertTrue(c.fails)

    def test_installer_absent_uses_installer_not_update(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake({("curl", "-fsSL", "https://x"): (0, "echo hi")})
            p._installers(make(t, f), {"pi": {"via": "installer", "url": "https://x", "shell": "sh", "update": ["pi", "update", "self"]}})
            self.assertIn(["sh"], f.calls)
            self.assertNotIn(["pi", "update", "self"], f.calls)

    def test_agent_updates_are_limited_to_declared_tools(self):
        with tempfile.TemporaryDirectory() as t:
            runner = Fake({
                ("omp", "plugin", "list"): (0, '{"npm":[{"name":"@org/tool"}],"marketplace":[{"id":"ext@market"}]}'),
                ("gh", "extension", "list"): (0, "gh poi\towner/gh-poi\tv1\ngh other\towner/gh-other\tv2"),
            })
            ctx = make(t, runner, which=lambda n: "/bin/" + n)
            (ctx.home / ".agents/skills/example").mkdir(parents=True)
            p._agents(ctx, {
                "omp/tool": {"via": "omp", "id": "npm:@org/tool"},
                "omp/ext": {"via": "omp", "id": "ext@market"},
                "gh/gh-poi": {"via": "gh", "id": "owner/gh-poi"},
                "skill/example": {"via": "skill", "id": "owner/repo"},
            })
            self.assertIn(["omp", "plugin", "upgrade", "@org/tool"], runner.calls)
            self.assertIn(["omp", "plugin", "upgrade", "ext@market"], runner.calls)
            self.assertIn(["gh", "extension", "upgrade", "poi"], runner.calls)
            self.assertIn(["skills", "update", "example", "-g", "-y"], [cmd[-5:] for cmd in runner.calls])
            self.assertFalse(any("--all" in cmd or "other" in cmd for cmd in runner.calls))

    def test_installer_pipes_script_not_shell_string(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake({("curl", "-fsSL", "https://x"): (0, "echo hi")})
            p._installers(make(t, f), {"tool": {"via": "installer", "url": "https://x", "shell": "sh", "args": ["a b"]}})
            self.assertIn(["sh", "-s", "--", "a b"], f.calls)

    def test_bad_os_rejected(self):
        with self.assertRaises(ValueError):
            p.install("/r", "/h", "windows", {}, dry_run=True)

    def test_unmanaged_mise_config_is_failure(self):
        with tempfile.TemporaryDirectory() as t:
            c = make(t)
            f = c.home / ".config/mise/config.toml"
            f.parent.mkdir(parents=True)
            f.write_text("x")
            p.sync_mise_config(c, PK)
            self.assertEqual(c.fails, ["mise config"])

    def test_launchagent_reload_waits_for_removal_and_stops_on_failure(self):
        with tempfile.TemporaryDirectory() as t:
            runner = Fake({("launchctl", "bootout", "--wait"): (5, "")})
            ctx = make(t, runner, os_name="macos")
            plist = ctx.home / "Library/LaunchAgents/com.andyhite.things-mcp.plist"
            binary = ctx.home / ".local/bin/things-mcp"
            for path in (plist, binary):
                path.parent.mkdir(parents=True)
                path.touch()
            stamp = "com.andyhite.things-mcp.sha256"
            ctx.state_set(stamp, "previous")
            p._launchagent(ctx, "things-mcp", binary)
            self.assertTrue(ctx.fails)
            self.assertEqual(ctx.state_get(stamp), "previous")
            self.assertFalse(any(cmd[1] == "bootstrap" for cmd in runner.calls))

            runner.responses.clear()
            ctx.fails.clear()
            p._launchagent(ctx, "things-mcp", binary)
            self.assertEqual(ctx.state_get(stamp), p._file_hash(plist))
            runner.calls.clear()
            p._launchagent(ctx, "things-mcp", binary)
            self.assertEqual([cmd[1] for cmd in runner.calls], ["print"])

    def test_mac_filebrowser_reloads_when_mise_switches_versions(self):
        with tempfile.TemporaryDirectory() as t:
            runner = Fake()
            ctx = make(t, runner, os_name="macos")
            plist = ctx.home / "Library/LaunchAgents/com.andyhite.filebrowser-quantum.plist"
            plist.parent.mkdir(parents=True)
            plist.touch()
            installs = ctx.home / ".local/share/mise/installs/github-gtsteffaniak-filebrowser"
            latest = installs / "latest"
            for version in ("1", "2"):
                binary = installs / version / "filebrowser-quantum"
                binary.parent.mkdir(parents=True)
                binary.touch(mode=0o755)
                latest.unlink(missing_ok=True)
                latest.symlink_to(version)
                p._filebrowser(ctx)
                self.assertEqual(runner.calls[-1][1], "bootstrap")
                p._filebrowser(ctx)
                self.assertEqual(runner.calls[-1][1], "print")

    def test_filebrowser_only_restarts_on_unit_changes(self):
        with tempfile.TemporaryDirectory() as t:
            runner = Fake()
            ctx = make(t, runner, which=lambda name: "/usr/bin/" + name)
            unit = ctx.home / ".config/systemd/user/filebrowser-quantum.service"
            binary = ctx.home / ".local/share/mise/shims/filebrowser-quantum"
            for path in (unit, binary):
                path.parent.mkdir(parents=True)
                path.touch()
            binary.chmod(0o755)
            for contents, action in [("first", "restart"), ("first", "start"), ("second", "restart")]:
                unit.write_text(contents)
                p._filebrowser(ctx)
                self.assertEqual(runner.calls[-1], ["systemctl", "--user", action, unit.name])
            self.assertTrue((ctx.home / "Public").is_dir())
            runner.responses[("systemctl", "--user", "show")] = (1, "")
            runner.calls.clear()
            p._filebrowser(ctx)
            self.assertEqual(len(runner.calls), 1)
            self.assertFalse(ctx.fails)

    def test_finish_nvchad_skips_when_hash_recorded(self):
        with tempfile.TemporaryDirectory() as t:
            f = Fake()
            c = make(t, f, which=lambda n: "/bin/" + n)
            (c.home / ".config/nvim").mkdir(parents=True)
            lock = c.home / ".config/nvim/lazy-lock.json"
            lock.write_text("{}")
            h = p._file_hash(lock)
            c.state_set("nvchad-lock.sha256", h)
            c.state_set("nvchad-mason.sha256", h)
            p._nvchad(c)
            self.assertEqual(f.calls, [])


if __name__ == "__main__":
    unittest.main()
