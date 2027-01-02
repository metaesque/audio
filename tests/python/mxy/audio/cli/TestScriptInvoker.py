"""Unit tests for mxy.audio.cli.ScriptInvoker."""

import io
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _cand in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

from mxy.audio import cli  # ScriptInvoker  # noqa: E402


class TestScriptInvoker(unittest.TestCase):
    """Single-SUT tests for ScriptInvoker path resolution, caching, and invoke."""

    def test_resolveScriptPath(self) -> None:
        """Resolve existing scripts with or without .py and reject traversal."""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp).resolve()
            sample = bin_dir / "sample_cmd.py"
            sample.write_text("def runCli(argv=()): return 0\n", encoding="utf-8")
            invoker = cli.ScriptInvoker(bin_dir=bin_dir)
            self.assertEqual(invoker.resolveScriptPath("sample_cmd"), sample)
            self.assertEqual(invoker.resolveScriptPath("sample_cmd.py"), sample)
            with self.assertRaises(ValueError):
                invoker.resolveScriptPath("../escape.py")
            with self.assertRaises(FileNotFoundError):
                invoker.resolveScriptPath("missing_cmd.py")

    def test_loadModule(self) -> None:
        """Load script module once and return cached module on repeat calls."""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp).resolve()
            script = bin_dir / "cached_cmd.py"
            script.write_text(
                "LOAD_MARKER = 42\ndef runCli(argv=()): return 0\n",
                encoding="utf-8",
            )
            invoker = cli.ScriptInvoker(bin_dir=bin_dir)
            first = invoker.loadModule("cached_cmd.py")
            second = invoker.loadModule("cached_cmd")
            self.assertIs(first, second)
            self.assertEqual(first.LOAD_MARKER, 42)

    def test_invoke_seam(self) -> None:
        """Delegate directly to injected invoker_fn without touching disk."""
        seen = []

        def _stub(name, argv):
            seen.append((name, list(argv)))
            return 7

        invoker = cli.ScriptInvoker(invoker_fn=_stub)
        rc = invoker.invoke("import_recordings.py", ["--dry-run"])
        self.assertEqual(rc, 7)
        self.assertEqual(seen, [("import_recordings.py", ["--dry-run"])])

    def test_invoke_systemexit(self) -> None:
        """Convert SystemExit codes and string errors into POSIX integers."""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp).resolve()
            (bin_dir / "ok_exit.py").write_text(
                "def runCli(argv=()): raise SystemExit(0)\n", encoding="utf-8"
            )
            (bin_dir / "err_exit.py").write_text(
                "def runCli(argv=()): raise SystemExit('bad flag')\n",
                encoding="utf-8",
            )
            err_buf = io.StringIO()
            invoker = cli.ScriptInvoker(bin_dir=bin_dir, err=err_buf)
            self.assertEqual(invoker.invoke("ok_exit.py", []), 0)
            self.assertEqual(invoker.invoke("err_exit.py", []), 1)
            self.assertTrue("bad flag" in err_buf.getvalue())

    def test_invoke_args(self) -> None:
        """Pass argv list into script runCli and return integer status."""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp).resolve()
            (bin_dir / "echo_len.py").write_text(
                "def runCli(argv=()): return len(list(argv))\n",
                encoding="utf-8",
            )
            invoker = cli.ScriptInvoker(bin_dir=bin_dir)
            self.assertEqual(invoker.invoke("echo_len", ["a", "b", "c"]), 3)


if __name__ == "__main__":
    unittest.main()
