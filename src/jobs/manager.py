"""Durable asynchronous job management for the trRosettaRNA2 MCP.

Structure prediction with PyRosetta refinement or a large MSA can run for
many minutes, which is longer than an MCP client will comfortably block on.
Every tool therefore has a ``submit_*`` form that returns a job id; this
manager runs the job in a background thread, persists its metadata so a
server restart can reconcile it, and exposes status / result / log / cancel.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
import time
import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from lib.path_utils import (
    resolve_allowed_directory,
    resolve_allowed_path,
    validate_job_id,
)

try:
    from loguru import logger
except ImportError:  # pragma: no cover - loguru is a declared dependency
    import logging

    logger = logging.getLogger(__name__)


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Keys handled explicitly rather than forwarded as --flags.
_RESERVED = {"job_name"}
_FLAGS = {"pyrosetta"}


class JobManager:
    """Run trRosettaRNA2 scripts as subprocesses with durable metadata."""

    def __init__(self, jobs_dir: Path | None = None):
        self.script_root = Path(__file__).resolve().parents[2]
        self.scripts_dir = self.script_root / "scripts"
        self.jobs_dir = resolve_allowed_directory(
            jobs_dir or self.script_root / "jobs", create=True
        )
        self._running: dict[str, subprocess.Popen] = {}
        self._adopted: dict[str, int] = {}
        self._lock = threading.RLock()
        self._recover_interrupted_jobs()
        logger.info(f"trRosettaRNA2 job manager ready (jobs_dir={self.jobs_dir})")

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    @staticmethod
    def _process_start_ticks(pid: int) -> int | None:
        """Return the Linux /proc starttime used to detect PID reuse."""
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            fields = stat.rsplit(")", 1)[1].strip().split()
            return int(fields[19])
        except (IndexError, OSError, ValueError):
            return None

    @classmethod
    def _process_alive(cls, pid: int, start_ticks: int | None = None) -> bool:
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            fields = stat.rsplit(")", 1)[1].strip().split()
            if fields and fields[0] == "Z":
                return False
        except (IndexError, OSError):
            pass
        if start_ticks is not None:
            current = cls._process_start_ticks(pid)
            if current is not None and current != start_ticks:
                return False
        return True

    def _job_dir(self, job_id: str) -> Path:
        validate_job_id(job_id)
        path = (self.jobs_dir / job_id).resolve()
        if path.parent != self.jobs_dir:
            raise ValueError("Job path escapes jobs root")
        return path

    def _save_metadata(self, job_id: str, metadata: dict[str, Any]) -> None:
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            temporary = job_dir / f"metadata-{uuid.uuid4().hex}.tmp"
            temporary.write_text(json.dumps(metadata, indent=2))
            temporary.replace(job_dir / "metadata.json")

    def _update_metadata(self, job_id: str, **updates: Any) -> dict[str, Any] | None:
        with self._lock:
            metadata = self._load_metadata(job_id)
            if metadata is None:
                return None
            metadata.update(updates)
            self._save_metadata(job_id, metadata)
            return metadata

    def _load_metadata(self, job_id: str) -> dict[str, Any] | None:
        path = self._job_dir(job_id) / "metadata.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    def _recover_interrupted_jobs(self) -> None:
        """Re-adopt live detached children or finalize stale jobs."""
        for job_dir in self.jobs_dir.glob("*/"):
            metadata = self._load_metadata(job_dir.name)
            if not metadata:
                continue
            if metadata.get("status") not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                continue
            pid = metadata.get("child_pid")
            start_ticks = metadata.get("child_start_ticks")
            if pid and self._process_alive(int(pid), start_ticks):
                self._adopt_job(job_dir.name, int(pid), start_ticks, metadata)
                continue

            result_file = job_dir / "result.json"
            if result_file.is_file():
                metadata["status"] = JobStatus.COMPLETED.value
                metadata["completed_at"] = self._now()
            else:
                metadata["status"] = JobStatus.FAILED.value
                metadata["error"] = "Interrupted by a server restart"
                metadata["completed_at"] = self._now()
            self._save_metadata(job_dir.name, metadata)

    def _adopt_job(
        self,
        job_id: str,
        pid: int,
        start_ticks: int | None,
        metadata: dict[str, Any],
    ) -> None:
        pgid = int(metadata.get("child_pgid") or pid)
        with self._lock:
            self._adopted[job_id] = pgid
        metadata["child_pgid"] = pgid
        metadata["child_start_ticks"] = start_ticks
        self._save_metadata(job_id, metadata)
        thread = threading.Thread(
            target=self._monitor_adopted,
            args=(job_id, pid, start_ticks, pgid),
            daemon=True,
        )
        thread.start()
        if metadata.get("cancel_requested"):
            self._terminate_pgid(pgid, pid)

    def _monitor_adopted(
        self,
        job_id: str,
        pid: int,
        start_ticks: int | None,
        pgid: int,
    ) -> None:
        while self._process_alive(pid, start_ticks):
            time.sleep(1.0)
        with self._lock:
            self._adopted.pop(job_id, None)
            metadata = self._load_metadata(job_id)
            if metadata is None:
                return
            if metadata.get("status") in {
                JobStatus.COMPLETED.value,
                JobStatus.FAILED.value,
                JobStatus.CANCELLED.value,
            }:
                return
            if metadata.get("cancel_requested"):
                metadata["status"] = JobStatus.CANCELLED.value
            elif (self._job_dir(job_id) / "result.json").is_file():
                metadata["status"] = JobStatus.COMPLETED.value
            else:
                metadata["status"] = JobStatus.FAILED.value
                metadata["error"] = "Detached job process ended without result.json"
            metadata["completed_at"] = self._now()
            self._save_metadata(job_id, metadata)

    def _command_for(self, script: Path, args: dict[str, Any]) -> list[str]:
        python_exe = Path(
            os.environ.get("TRRNA2_PYTHON", self.script_root / "env" / "bin" / "python")
        )
        if not python_exe.is_file():
            raise FileNotFoundError(f"Job interpreter not found: {python_exe}")
        command = [str(python_exe), str(script)]
        for key, value in args.items():
            if key in _RESERVED or value is None:
                continue
            option = "--" + key.replace("_", "-")
            if key in _FLAGS or isinstance(value, bool):
                if value:
                    command.append(option)
                continue
            command.extend([option, str(value)])
        return command

    # ------------------------------------------------------------- submission

    def submit_job(
        self,
        script_name: str,
        args: dict[str, Any],
        job_name: str | None = None,
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:8]
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=False)

        script = Path(script_name)
        if not script.is_absolute():
            script = self.scripts_dir / script
        script = resolve_allowed_path(script, must_exist=True)

        metadata = {
            "job_id": job_id,
            "job_name": job_name or f"trrna2_{script.stem}_{job_id}",
            "script": str(script),
            "args": args,
            "status": JobStatus.PENDING.value,
            "submitted_at": self._now(),
            "started_at": None,
            "completed_at": None,
            "error": None,
            "child_pid": None,
            "child_pgid": None,
            "child_start_ticks": None,
            "cancel_requested": False,
        }
        self._save_metadata(job_id, metadata)

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, script, args, job_dir, timeout_seconds),
            daemon=True,
        )
        thread.start()
        return {
            "status": "submitted",
            "job_id": job_id,
            "message": f"Job submitted. Use get_job_status('{job_id}') to check progress.",
        }

    def run_sync(
        self,
        script_name: str,
        args: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Submit and wait, returning the job result (used by the sync tools)."""
        submitted = self.submit_job(script_name, args, timeout_seconds=timeout_seconds)
        job_id = submitted["job_id"]
        deadline = None if timeout_seconds is None else time.time() + timeout_seconds + 30
        while True:
            metadata = self._load_metadata(job_id) or {}
            if metadata.get("status") not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                break
            if deadline is not None and time.time() > deadline:
                self.cancel_job(job_id)
                break
            time.sleep(1.0)
        return self.get_job_result(job_id)

    def _run_job(
        self,
        job_id: str,
        script: Path,
        args: dict[str, Any],
        job_dir: Path,
        timeout_seconds: float | None,
    ) -> None:
        metadata = self._load_metadata(job_id) or {}
        log_file = job_dir / "job.log"
        result_path = job_dir / "result.json"
        process: subprocess.Popen | None = None
        try:
            if metadata.get("cancel_requested") or metadata.get("status") == JobStatus.CANCELLED.value:
                self._finalize_job(job_id, JobStatus.CANCELLED.value)
                return

            command = self._command_for(script, args)
            env = dict(os.environ)
            env["PYTHONNOUSERSITE"] = "1"
            env["TRRNA2_RESULT_PATH"] = str(result_path)

            with self._lock:
                metadata = self._load_metadata(job_id) or metadata
                if metadata.get("cancel_requested") or metadata.get("status") == JobStatus.CANCELLED.value:
                    metadata["status"] = JobStatus.CANCELLED.value
                    metadata["completed_at"] = self._now()
                    self._save_metadata(job_id, metadata)
                    return
                with log_file.open("w") as log:
                    process = subprocess.Popen(
                        command, cwd=self.script_root, env=env,
                        stdout=log, stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                self._running[job_id] = process
                metadata.update({
                    "status": JobStatus.RUNNING.value,
                    "started_at": self._now(),
                    "command": command,
                    "child_pid": process.pid,
                    "child_pgid": os.getpgid(process.pid),
                    "child_start_ticks": self._process_start_ticks(process.pid),
                    "error": None,
                })
                self._save_metadata(job_id, metadata)

            try:
                returncode = process.wait(timeout=timeout_seconds)
                timeout_error = None
            except subprocess.TimeoutExpired:
                self._terminate(process)
                returncode = -1
                timeout_error = f"Timed out after {timeout_seconds}s"

            latest = self._load_metadata(job_id) or metadata
            if latest.get("cancel_requested"):
                self._finalize_job(job_id, JobStatus.CANCELLED.value)
            elif returncode == 0:
                self._finalize_job(job_id, JobStatus.COMPLETED.value, returncode=returncode)
            else:
                self._finalize_job(
                    job_id,
                    JobStatus.FAILED.value,
                    error=timeout_error or f"Process exited with code {returncode}",
                    returncode=returncode,
                )
        except Exception as exc:  # noqa: BLE001 - surfaced to the caller as job state
            if process is not None and process.poll() is None:
                self._terminate(process)
            self._finalize_job(
                job_id,
                JobStatus.FAILED.value,
                error=f"{type(exc).__name__}: {exc}",
            )
        finally:
            with self._lock:
                self._running.pop(job_id, None)

    def _finalize_job(
        self,
        job_id: str,
        status: str,
        *,
        error: str | None = None,
        returncode: int | None = None,
    ) -> None:
        with self._lock:
            metadata = self._load_metadata(job_id)
            if metadata is None:
                return
            current = metadata.get("status")
            if status != JobStatus.CANCELLED.value and current in {
                JobStatus.COMPLETED.value,
                JobStatus.FAILED.value,
                JobStatus.CANCELLED.value,
            }:
                return
            if metadata.get("cancel_requested"):
                status = JobStatus.CANCELLED.value
            metadata["status"] = status
            metadata["completed_at"] = self._now()
            if returncode is not None:
                metadata["returncode"] = returncode
            if error is not None:
                metadata["error"] = error
            elif status == JobStatus.CANCELLED.value:
                metadata["error"] = "Cancelled by user request"
            self._save_metadata(job_id, metadata)

    @staticmethod
    def _terminate(process: subprocess.Popen) -> None:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                process.kill()

    @classmethod
    def _terminate_pgid(cls, pgid: int, pid: int) -> None:
        try:
            os.killpg(pgid, signal.SIGTERM)
        except (OSError, ProcessLookupError):
            try:
                os.kill(pid, signal.SIGTERM)
            except (OSError, ProcessLookupError):
                return
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if not cls._process_alive(pid):
                return
            time.sleep(0.1)
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            try:
                os.kill(pid, signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass

    # ------------------------------------------------------------- inspection

    def get_job_status(self, job_id: str) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        return {
            "status": "success",
            "job_id": job_id,
            "job_name": metadata.get("job_name"),
            "job_status": metadata.get("status"),
            "submitted_at": metadata.get("submitted_at"),
            "started_at": metadata.get("started_at"),
            "completed_at": metadata.get("completed_at"),
            "error": metadata.get("error"),
        }

    def get_job_result(self, job_id: str) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        job_status = metadata.get("status")
        if job_status in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
            return {"status": "pending", "job_id": job_id, "job_status": job_status,
                    "message": "Job is still running."}
        result_file = self._job_dir(job_id) / "result.json"
        payload: dict[str, Any] = {"status": "success" if job_status == JobStatus.COMPLETED.value
                                   else "error",
                                   "job_id": job_id, "job_status": job_status}
        if metadata.get("error"):
            payload["error"] = metadata["error"]
        if result_file.is_file():
            try:
                payload["result"] = json.loads(result_file.read_text())
            except json.JSONDecodeError:
                payload["error"] = "Result file is not valid JSON"
        elif job_status == JobStatus.COMPLETED.value:
            payload["status"] = "error"
            payload["error"] = "Job completed but wrote no result.json"
        payload["log_tail"] = self.get_job_log(job_id, tail=20).get("lines", [])
        return payload

    def get_job_log(self, job_id: str, tail: int = 50) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        log_file = self._job_dir(job_id) / "job.log"
        if not log_file.is_file():
            return {"status": "success", "job_id": job_id, "lines": []}
        lines = log_file.read_text(errors="replace").splitlines()
        return {"status": "success", "job_id": job_id,
                "lines": lines[-tail:] if tail > 0 else lines,
                "total_lines": len(lines)}

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            metadata = self._load_metadata(job_id)
            if metadata is None:
                return {"status": "error", "error": f"Unknown job: {job_id}"}
            status = metadata.get("status")
            if status not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                return {"status": "success", "job_id": job_id,
                        "message": f"Job already {status}"}
            metadata["cancel_requested"] = True
            if status == JobStatus.PENDING.value and not metadata.get("child_pid"):
                metadata["status"] = JobStatus.CANCELLED.value
                metadata["completed_at"] = self._now()
                metadata["error"] = "Cancelled before start"
                self._save_metadata(job_id, metadata)
                return {"status": "success", "job_id": job_id,
                        "job_status": JobStatus.CANCELLED.value,
                        "message": "Cancelled before start"}
            self._save_metadata(job_id, metadata)
            process = self._running.get(job_id)
            pgid = self._adopted.get(job_id) or metadata.get("child_pgid")
            pid = metadata.get("child_pid")

        if process is not None:
            self._terminate(process)
        elif pid and pgid:
            self._terminate_pgid(int(pgid), int(pid))
        self._finalize_job(job_id, JobStatus.CANCELLED.value)
        return {"status": "success", "job_id": job_id,
                "job_status": JobStatus.CANCELLED.value,
                "message": "Cancellation completed"}

    def list_jobs(self, status: str | None = None) -> dict[str, Any]:
        jobs = []
        for job_dir in sorted(self.jobs_dir.glob("*/")):
            metadata = self._load_metadata(job_dir.name)
            if not metadata:
                continue
            if status and metadata.get("status") != status:
                continue
            jobs.append({
                "job_id": metadata.get("job_id"),
                "job_name": metadata.get("job_name"),
                "job_status": metadata.get("status"),
                "submitted_at": metadata.get("submitted_at"),
                "completed_at": metadata.get("completed_at"),
            })
        jobs.sort(key=lambda item: item.get("submitted_at") or "", reverse=True)
        return {"status": "success", "count": len(jobs), "jobs": jobs}


job_manager = JobManager()
