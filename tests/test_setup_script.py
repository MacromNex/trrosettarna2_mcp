from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")
PINNED_COMMIT = "72d49c7a1650851fa1b2353802ffca05d90958f3"


def executable(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class SetupScriptTests(unittest.TestCase):
    def test_fresh_setup_clones_and_verifies_pinned_upstream(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            shutil.copy2(REPO_ROOT / "quick_setup.sh", root / "quick_setup.sh")
            fakebin = root / "fakebin"
            fakebin.mkdir()
            git_log = root / "git.log"
            git_rev_log = root / "git-rev.log"

            executable(
                fakebin / "git",
                f"""#!/bin/bash
printf '%s\\n' "$*" >> "{git_log}"
case "$*" in
  clone\\ *)
    for arg in "$@"; do target="$arg"; done
    mkdir -p "$target"
    printf 'name: trRNA2\\n' > "$target/environment.yml"
    ;;
  *"rev-parse HEAD"*)
    printf '%s\\n' "{PINNED_COMMIT}" > "{git_rev_log}"
    printf '%s\\n' "{PINNED_COMMIT}"
    ;;
esac
exit 0
""",
            )
            mamba_body = """#!/bin/bash
prefix=""
previous=""
for arg in "$@"; do
  if [ "$previous" = "-p" ]; then prefix="$arg"; fi
  previous="$arg"
done
if [ -z "$prefix" ]; then prefix="./env"; fi
mkdir -p "$prefix/bin"
cat > "$prefix/bin/pip" <<'SH'
#!/bin/bash
exit 0
SH
cat > "$prefix/bin/python" <<'SH'
#!/bin/bash
exit 0
SH
chmod +x "$prefix/bin/pip" "$prefix/bin/python"
exit 0
"""
            executable(fakebin / "mamba", mamba_body)
            executable(fakebin / "conda", mamba_body)
            executable(
                fakebin / "wget",
                "#!/bin/bash\ntouch params_trRNA2.tar.bz2\nexit 0\n",
            )
            executable(
                fakebin / "tar",
                "#!/bin/bash\nmkdir -p params\nexit 0\n",
            )

            env = dict(os.environ)
            env["PATH"] = f"{fakebin}:/usr/bin:/bin"
            env["GIT_LOG"] = str(git_log)
            completed = subprocess.run(
                ["bash", "quick_setup.sh"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(git_log.exists(), "fresh setup never invoked git")
            self.assertIn("clone", git_log.read_text())
            self.assertTrue(git_rev_log.exists(), "setup did not verify upstream HEAD")
            self.assertEqual(git_rev_log.read_text().strip(), PINNED_COMMIT)
            self.assertTrue((root / "repo" / "trRosettaRNA2" / "environment.yml").is_file())


if __name__ == "__main__":
    unittest.main()
