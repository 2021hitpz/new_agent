"""进程管理：subprocess.Popen + 内存 dict<pid, ProcessHandle>。"""
from __future__ import annotations

import asyncio
import os
import shlex
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from ..config import config


@dataclass
class ProcessHandle:
    """一个被 worker 管理的后台进程。"""

    pid: str  # worker 内部分配的 ID（非 OS pid）
    os_pid: int
    command: str
    started_at: float
    process: subprocess.Popen
    stdout_buf: list[str] = field(default_factory=list)
    stderr_buf: list[str] = field(default_factory=list)
    exit_code: int | None = None
    finished: bool = False
    cwd: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "os_pid": self.os_pid,
            "command": self.command,
            "started_at": self.started_at,
            "exit_code": self.exit_code,
            "finished": self.finished,
            "cwd": self.cwd,
        }


_processes: dict[str, ProcessHandle] = {}
_lock = threading.Lock()


def _reader_thread(proc: subprocess.Popen, handle: ProcessHandle) -> None:
    """后台线程读取 stdout/stderr 到内存 buffer。"""
    try:
        if proc.stdout:
            for line in iter(proc.stdout.readline, b""):
                try:
                    text = line.decode("utf-8", errors="replace")
                except Exception:
                    text = str(line)
                with _lock:
                    handle.stdout_buf.append(text)
                if handle.finished:
                    break
        if proc.stderr:
            for line in iter(proc.stderr.readline, b""):
                try:
                    text = line.decode("utf-8", errors="replace")
                except Exception:
                    text = str(line)
                with _lock:
                    handle.stderr_buf.append(text)
                if handle.finished:
                    break
    except Exception:
        pass


def _wait_thread(proc: subprocess.Popen, handle: ProcessHandle) -> None:
    """等待进程退出，记录 exit_code。"""
    code = proc.wait()
    with _lock:
        handle.exit_code = code
        handle.finished = True


def start_process(
    command: str,
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> ProcessHandle:
    """启动后台进程。"""
    pid = uuid.uuid4().hex[:12]
    root = config.workspace_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    work_cwd = str(root / cwd) if cwd else str(root)
    Path_cls = __import__("pathlib").Path
    Path_cls(work_cwd).mkdir(parents=True, exist_ok=True)

    merged_env = os.environ.copy()
    merged_env.update(config.injected_env)
    if env:
        merged_env.update(env)

    proc = subprocess.Popen(
        shlex.split(command) if isinstance(command, str) else command,
        cwd=work_cwd,
        env=merged_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.PIPE,
        # 子进程在独立进程组，便于 kill
        start_new_session=True,
    )
    handle = ProcessHandle(
        pid=pid,
        os_pid=proc.pid,
        command=command,
        started_at=time.time(),
        process=proc,
        cwd=cwd or ".",
    )
    with _lock:
        _processes[pid] = handle

    # 启动后台线程读取输出
    t1 = threading.Thread(
        target=_reader_thread, args=(proc, handle), daemon=True
    )
    t1.start()
    t2 = threading.Thread(
        target=_wait_thread, args=(proc, handle), daemon=True
    )
    t2.start()
    return handle


def list_processes() -> list[dict[str, Any]]:
    with _lock:
        return [h.to_dict() for h in _processes.values()]


def get_process(pid: str) -> ProcessHandle | None:
    with _lock:
        return _processes.get(pid)


def kill_process(pid: str, force: bool = False) -> dict[str, Any]:
    with _lock:
        h = _processes.get(pid)
    if h is None:
        return {"pid": pid, "killed": False, "error": "进程不存在"}
    if h.finished:
        return {"pid": pid, "killed": False, "exit_code": h.exit_code}
    try:
        if force:
            os.killpg(os.getpgid(h.os_pid), signal.SIGKILL)
        else:
            os.killpg(os.getpgid(h.os_pid), signal.SIGTERM)
    except ProcessLookupError:
        pass
    return {"pid": pid, "killed": True, "signal": "SIGKILL" if force else "SIGTERM"}


def write_stdin(pid: str, data: str) -> dict[str, Any]:
    with _lock:
        h = _processes.get(pid)
    if h is None:
        return {"pid": pid, "written": False, "error": "进程不存在"}
    if h.process.stdin is None:
        return {"pid": pid, "written": False, "error": "stdin 不可用"}
    try:
        h.process.stdin.write(data.encode("utf-8"))
        h.process.stdin.flush()
    except (BrokenPipeError, OSError) as e:
        return {"pid": pid, "written": False, "error": str(e)}
    return {"pid": pid, "written": True, "bytes": len(data)}


def read_output(
    pid: str,
    *,
    source: str = "stdout",
    tail: int = 200,
    filter_str: str | None = None,
) -> dict[str, Any]:
    with _lock:
        h = _processes.get(pid)
    if h is None:
        return {"pid": pid, "error": "进程不存在"}
    buf = h.stdout_buf if source == "stdout" else h.stderr_buf
    lines = list(buf)
    if filter_str:
        lines = [ln for ln in lines if filter_str in ln]
    if tail and tail > 0:
        lines = lines[-tail:]
    return {
        "pid": pid,
        "source": source,
        "lines": lines,
        "total_lines_in_buf": len(buf),
        "finished": h.finished,
        "exit_code": h.exit_code,
    }


def cleanup_finished(max_keep: int = 50) -> int:
    """清理过多的已完成进程记录。"""
    with _lock:
        if len(_processes) <= max_keep:
            return 0
        finished = [
            (pid, h) for pid, h in _processes.items() if h.finished
        ]
        # 按 started_at 升序删
        finished.sort(key=lambda kv: kv[1].started_at)
        n = len(_processes) - max_keep
        for pid, _ in finished[:n]:
            _processes.pop(pid, None)
        return min(n, len(finished))


async def exec_command(
    command: str,
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    """同步执行命令并等待返回。"""
    root = config.workspace_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    work_cwd = str(root / cwd) if cwd else str(root)
    import pathlib
    pathlib.Path(work_cwd).mkdir(parents=True, exist_ok=True)
    merged_env = os.environ.copy()
    merged_env.update(config.injected_env)
    if env:
        merged_env.update(env)

    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=work_cwd,
        env=merged_env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=float(timeout)
        )
        return {
            "command": command,
            "exit_code": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
            "duration_ms": None,
        }
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return {
            "command": command,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"[timeout after {timeout}s]",
            "duration_ms": timeout * 1000,
            "timeout": True,
        }
