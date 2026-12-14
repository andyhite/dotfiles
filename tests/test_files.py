import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import files
from lib.files import plan, reconcile, capture


def w(p, s="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s)


class T(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        d = Path(temp.name).resolve()
        self.root, self.home = d / "r", d / "h"
        self.home.mkdir()
        self.a, self.b = self.root / "common", self.root / "common/_linux"
        self.priv = self.home / ".config/dot"
        patch = mock.patch.object(files, "TAILSCALE_APP", d / "none")
        patch.start()
        self.addCleanup(patch.stop)

    def plan(self):
        return plan(self.root, self.home, [self.a, self.b, self.priv])

    def test_child_overrides_and_private_ignored(self):
        w(self.a / "symlinks/.x", "a"); w(self.b / "copies/.x", "b"); w(self.priv / "symlinks/.y")
        p = self.plan()
        self.assertEqual(p[".x"].kind, "copy")
        self.assertNotIn(".y", p)
        self.assertIn(".local/bin/dot", p)

    def test_collision_and_private_link(self):
        w(self.a / "symlinks/.config/nvim/init.lua")
        self.assertEqual(self.plan()[".config/nvim"].source, self.a / "symlinks/.config/nvim")
        self.assertNotIn(".config/nvim/init.lua", self.plan())
        w(self.b / "symlinks/.config/nvim/init.lua", "linux")
        self.assertTrue(reconcile(self.home, self.plan(), apply=True))
        self.assertEqual((self.home / ".config/nvim/init.lua").read_text(), "linux")
        w(self.b / "copies/.config/nvim/other.lua")
        with self.assertRaises(ValueError):
            self.plan()
        (self.b / "copies/.config/nvim/other.lua").unlink()
        w(self.a / "seeds/.s"); w(self.b / "symlinks/.s")
        with self.assertRaises(ValueError):
            self.plan()

    def test_tailscale_needs_app(self):
        w(self.a / "symlinks/.local/bin/tailscale")
        self.assertNotIn(".local/bin/tailscale", self.plan())

    def test_copy_drift_and_backup(self):
        w(self.a / "copies/.c", "v1")
        e = self.plan()
        self.assertTrue(reconcile(self.home, e, apply=True))
        w(self.a / "copies/.c", "v2")
        self.assertTrue(reconcile(self.home, self.plan(), apply=True))  # repo moved, safe
        self.assertEqual((self.home / ".c").read_text(), "v2")
        w(self.home / ".c", "local")
        w(self.a / "copies/.c", "v3")
        e = self.plan()
        self.assertFalse(reconcile(self.home, e, apply=True))
        self.assertEqual((self.home / ".c").read_text(), "local")
        self.assertTrue(reconcile(self.home, e, apply=True, backup=True))
        self.assertEqual((self.home / ".c").read_text(), "v3")
        self.assertEqual(len(list((self.home / ".local/state/dot/backups").rglob(".c"))), 1)

    def test_seed_never_touched_and_copy_renders_home(self):
        w(self.a / "seeds/.s", "seed"); w(self.home / ".s", "mine")
        w(self.a / "copies/a.plist", "<p>{{ home }}</p>")
        reconcile(self.home, self.plan(), apply=True)
        self.assertEqual((self.home / ".s").read_text(), "mine")
        self.assertEqual((self.home / "a.plist").stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.home / "a.plist").read_text(), f"<p>{self.home}</p>")

    def test_capture_cannot_replace_placeholders_with_local_paths(self):
        source = self.a / "copies/.conf"
        template = "{{ home }}/a {{ home }}/b {{ unknown }}"
        w(source, template)
        entries = self.plan()
        reconcile(self.home, entries, apply=True)
        deployed = self.home / ".conf"
        self.assertEqual(deployed.read_text(), f"{self.home}/a {self.home}/b {{{{ unknown }}}}")
        self.assertTrue(reconcile(self.home, entries))
        deployed.write_text("local edit")
        with self.assertRaisesRegex(ValueError, "placeholder"):
            capture(self.home, entries, ".conf")
        self.assertEqual(source.read_text(), template)

    def test_dry_run_and_symlink_parent(self):
        w(self.a / "copies/d/f")
        self.assertTrue(reconcile(self.home, self.plan(), apply=True, dry_run=True))
        self.assertFalse((self.home / "d").exists())
        (self.home / "d").symlink_to(self.root)
        self.assertFalse(reconcile(self.home, self.plan(), apply=True, backup=True))
        self.assertFalse((self.root / "f").exists())

    def test_capture(self):
        k = files.ALIASES["tern"]
        w(self.a / "copies" / k, "old")
        w(self.a / "symlinks/.f")
        e = self.plan()
        self.assertTrue(reconcile(self.home, e, apply=True))
        (self.home / k).write_text("new")
        with self.assertRaises(ValueError):
            capture(self.home, e, ".f")
        with self.assertRaises(ValueError):
            capture(self.home, e, ".ssh/id")
        capture(self.home, e, "tern", dry_run=True)
        self.assertEqual((self.a / "copies" / k).read_text(), "old")
        capture(self.home, e, "tern")
        self.assertEqual((self.a / "copies" / k).read_text(), "new")

    def test_seed_cannot_change_kind(self):
        w(self.a / "seeds/.s")
        for sub in ("copies", "symlinks"):
            w(self.b / sub / ".s")
            with self.assertRaises(ValueError):
                self.plan()
            (self.b / sub / ".s").unlink()

    def test_omp_config_private(self):
        k = ".omp/agent/config.yml"
        w(self.a / "copies" / k, "c")
        self.assertTrue(self.plan()[k].private)
        w(self.b / "symlinks" / k)
        with self.assertRaises(ValueError):
            self.plan()
        (self.b / "symlinks" / k).unlink()
        reconcile(self.home, self.plan(), apply=True)
        self.assertEqual((self.home / k).stat().st_mode & 0o777, 0o600)
        for d in (".omp", ".omp/agent"):
            self.assertEqual((self.home / d).stat().st_mode & 0o777, 0o700)
        (self.home / k).chmod(0o644)
        reconcile(self.home, self.plan(), apply=True)
        self.assertEqual((self.home / k).stat().st_mode & 0o777, 0o600)

    def test_state_symlink_refused(self):
        w(self.a / "copies/.c")
        (self.home / ".local").mkdir()
        (self.home / ".local/state").symlink_to(self.root)
        with self.assertRaises(ValueError):
            reconcile(self.home, self.plan(), apply=True)
        self.assertFalse((self.root / "dot").exists())

    def test_backup_stamp_collision(self):
        w(self.a / "copies/.c", "v")
        e = self.plan()
        with mock.patch.object(files.time, "strftime", return_value="T"):
            for _ in range(2):
                w(self.home / ".c", "mine")
                reconcile(self.home, e, apply=True, backup=True)
        self.assertEqual(len(list((self.home / ".local/state/dot/backups").rglob(".c"))), 2)

    def test_capture_refuses_stale_baseline(self):
        k = files.ALIASES["omp"]
        w(self.a / "copies" / k, "v1"); w(self.home / k, "edited")
        e = self.plan()
        with self.assertRaises(ValueError):  # no baseline, differs
            capture(self.home, e, "omp")
        w(self.home / k, "v1")
        reconcile(self.home, e, apply=True)
        w(self.home / k, "edited"); w(self.a / "copies" / k, "v2")  # repo moved on
        with self.assertRaises(ValueError):
            capture(self.home, self.plan(), "omp")
        self.assertEqual((self.a / "copies" / k).read_text(), "v2")

    def test_link_update_managed_only(self):
        w(self.a / "symlinks/.l", "1")
        reconcile(self.home, self.plan(), apply=True)
        (self.a / "symlinks/.l").rename(self.a / "symlinks/.m")
        w(self.b / "symlinks/.l", "2")
        self.assertTrue(reconcile(self.home, self.plan(), apply=True))  # our link, repointed
        self.assertEqual((self.home / ".l").resolve(), (self.b / "symlinks/.l").resolve())
        (self.home / ".l").unlink()
        (self.home / ".l").symlink_to(self.root)  # foreign link
        self.assertFalse(reconcile(self.home, self.plan(), apply=True))
        self.assertEqual((self.home / ".l").resolve(), self.root.resolve())

    def test_seed_exclusive(self):
        w(self.a / "seeds/.s", "seed")
        real = files.os.open
        def racing(path, flags, mode=0o777):
            if str(path).endswith("/.s"):
                Path(path).write_text("mine")
            return real(path, flags, mode)
        with mock.patch.object(files.os, "open", racing):
            reconcile(self.home, self.plan(), apply=True)
        self.assertEqual((self.home / ".s").read_text(), "mine")


if __name__ == "__main__":
    unittest.main()
