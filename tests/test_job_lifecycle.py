from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

os.environ["TRRNA2_PYTHON"] = sys.executable
os.environ["TRRNA2_ALLOWED_ROOTS"] = os.pathsep.join(
    [str(REPO_ROOT), str(TEST_ROOT)]
)

from jobs.manager import JobManager  # noqa: E402


def process_start_ticks(pid: int) -> int:
    stat = Path(f"/proc/{pid}/stat").read_text()
    fields = stat.rsplit(")", 1)[1].strip().split()
    return int(fields[19])


class JobLifecycleTests(unittest.TestCase):
    def test_pre_cancelled_pending_job_does_not_start(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            jobs = root / "jobs"
            marker = root / "started.marker"
            script = root / "started.py"
            jobs.mkdir()
            script.write_text(
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('started')\n",
                encoding="utf-8",
            )
            job_id = "cancelled01"
            job_dir = jobs / job_id
            job_dir.mkdir()
            (job_dir / "metadata.json").write_text(
                json.dumps(
                    {
                        "job_id": job_id,
                        "job_name": "pre-cancelled",
                        "script": str(script),
                        "args": {},
                        "status": "pending",
                        "submitted_at": "2026-12-07T00:00:00+08:00",
                        "started_at": None,
                        "completed_at": None,
                        "error": None,
                        "child_pid": None,
                        "cancel_requested": True,
                    }
                ),
                encoding="utf-8",
            )

            manager = JobManager(jobs_dir=jobs)
            manager._run_job(job_id, script, {}, job_dir, None)  # noqa: SLF001

            self.assertFalse(marker.exists())
            self.assertEqual(manager.get_job_status(job_id)["job_status"], "cancelled")

    def test_restart_can_cancel_live_detached_child(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            jobs = root / "jobs"
            jobs.mkdir()
            child = subprocess.Popen(["sleep", "30"], start_new_session=True)
            try:
                job_id = "livechild1"
                job_dir = jobs / job_id
                job_dir.mkdir()
                (job_dir / "metadata.json").write_text(
                    json.dumps(
                        {
                            "job_id": job_id,
                            "job_name": "live-detached-child",
                            "script": "/nonexistent",
                            "args": {},
                            "status": "running",
                            "submitted_at": "2026-12-07T00:00:00+08:00",
                            "started_at": "2026-12-07T00:00:01+08:00",
                            "completed_at": None,
                            "error": None,
                            "child_pid": child.pid,
                            "child_pgid": os.getpgid(child.pid),
                            "child_start_ticks": process_start_ticks(child.pid),
                            "cancel_requested": False,
                        }
                    ),
                    encoding="utf-8",
                )

                manager = JobManager(jobs_dir=jobs)
                manager.cancel_job(job_id)
                deadline = time.monotonic() + 5
                while child.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)

                self.assertIsNotNone(child.poll())
                self.assertEqual(manager.get_job_status(job_id)["job_status"], "cancelled")
            finally:
                if child.poll() is None:
                    try:
                        os.killpg(os.getpgid(child.pid), 15)
                    except (OSError, ProcessLookupError):
                        child.terminate()
                    child.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
