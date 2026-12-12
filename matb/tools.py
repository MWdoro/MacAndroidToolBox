"""工具链定位与命令执行引擎。"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Sequence

MAC_COMMON_DIRS = [
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/opt/local/bin",
    os.path.expanduser("~/Library/Android/sdk/platform-tools"),
    os.path.expanduser("~/Android/sdk/platform-tools"),
    os.path.expanduser("~/Library/Python/3.12/bin"),
    os.path.expanduser("~/Library/Python/3.11/bin"),
    "/usr/bin",
    "/bin",
    "/usr/sbin",
    "/sbin",
]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> str:
    if is_frozen():
        # .app/Contents/MacOS/macAndroidToolBox
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bundled_dirs() -> list[str]:
    root = app_root()
    dirs = [os.path.join(root, "tools")]
    if is_frozen():
        dirs.append(os.path.join(os.path.dirname(root), "Resources", "tools"))
    return [d for d in dirs if os.path.isdir(d)]


def base_env() -> dict:
    env = dict(os.environ)
    parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    for d in reversed(MAC_COMMON_DIRS):
        if d not in parts and os.path.isdir(d):
            parts.insert(0, d)
    env["PATH"] = os.pathsep.join(parts)
    env.setdefault("LANG", "zh_CN.UTF-8")
    env["ADB_TRACE"] = env.get("ADB_TRACE", "")
    return env


def find_tool(name: str, custom: str = "") -> str | None:
    exe = name + (".exe" if os.name == "nt" else "")
    if custom:
        custom = os.path.expanduser(custom.strip())
        if os.path.isdir(custom):
            candidate = os.path.join(custom, exe)
            if os.path.isfile(candidate):
                return candidate
        elif os.path.isfile(custom) and os.access(custom, os.X_OK):
            return custom
    for d in bundled_dirs():
        candidate = os.path.join(d, exe)
        if os.path.isfile(candidate):
            try:
                os.chmod(candidate, 0o755)
            except OSError:
                pass
            return candidate
    env = base_env()
    found = None
    for d in env["PATH"].split(os.pathsep):
        candidate = os.path.join(d, exe)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            found = candidate
            break
    if not found:
        import shutil
        found = shutil.which(name, path=env["PATH"])
    return found


def fmt_cmd(argv: Sequence[str]) -> str:
    out = []
    for part in argv:
        if not part:
            continue
        if any(ch in part for ch in " \t\"'$&|<>()"):
            out.append(shlex.quote(part))
        else:
            out.append(part)
    return " ".join(out)


def query(argv: Sequence[str], timeout: float = 8, cwd: str | None = None) -> tuple[int, str]:
    """同步执行，返回 (退出码, 合并输出)。用于设备轮询等短命令。"""
    try:
        proc = subprocess.run(
            list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, cwd=cwd, env=base_env(),
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return proc.returncode, (proc.stdout or "").strip()
    except FileNotFoundError:
        return 127, f"未找到可执行文件：{argv[0]}"
    except subprocess.TimeoutExpired:
        return 124, "命令执行超时"
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


@dataclass
class Tool:
    name: str
    path: str | None = None
    version: str = ""
    note: str = ""
    issue: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.path)

    def argv(self) -> list[str]:
        if not self.path:
            return []
        if self.note == "python-module":
            return [sys.executable, "-m", "edl"]
        return [self.path]


@dataclass
class ToolChain:
    adb: Tool = field(default_factory=lambda: Tool("adb"))
    fastboot: Tool = field(default_factory=lambda: Tool("fastboot"))
    edl: Tool = field(default_factory=lambda: Tool("edl"))

    def __post_init__(self):
        self.refresh()

    # ---------------------------------------------------------- 探测
    def refresh(self, adb_path: str = "", fastboot_path: str = "", edl_path: str = "") -> None:
        self.adb = self._resolve("adb", adb_path, version_args=("--version",))
        self.fastboot = self._resolve("fastboot", fastboot_path, version_args=("--version",))
        self.edl = self._resolve("edl", edl_path, version_args=("--version",))
        if self.edl.ok:
            self.edl.issue = self._check_edl(self.edl.argv())
        if not self.edl.ok and not is_frozen():
            try:
                import importlib.util
                if importlib.util.find_spec("edl") is not None:
                    argv = [sys.executable, "-m", "edl"]
                    if not self._check_edl(argv):
                        self.edl = Tool("edl", sys.executable,
                                        self._version(argv, ("--version",)), "python-module")
            except Exception:
                pass

    # bkerler/edl 的 CLI 帮助里必然出现这些词；PyPI 上的 edl 只是同名阅读库
    EDL_SIGNATURES = ("sahara", "firehose", "printgpt", "qualcomm")

    @classmethod
    def _check_edl(cls, prefix: Sequence[str]) -> str:
        """确认 edl 是 Qualcomm 客户端，返回问题描述（空串表示正常）。"""
        _, out = query(list(prefix) + ["--help"], timeout=8)
        low = out.lower()
        if any(sig in low for sig in cls.EDL_SIGNATURES):
            return ""
        if "cannot be directly executed" in low or "no module named" in low:
            return "这个 edl 无法作为命令行程序运行"
        if "edl reading" in low or "simple edl" in low:
            return "安装的是 PyPI 同名包（EDL 阅读库），不是 Qualcomm EDL 客户端"
        return "未识别为 bkerler/edl 客户端，命令可能不被支持"

    def _resolve(self, name: str, custom: str, version_args: tuple[str, ...]) -> Tool:
        path = find_tool(name, custom)
        tool = Tool(name, path)
        if path:
            tool.version = self._version([path], version_args)
        return tool

    @staticmethod
    def _version(prefix: Sequence[str], args: Sequence[str]) -> str:
        code, out = query(list(prefix) + list(args), timeout=6)
        first = ""
        for line in out.splitlines():
            line = line.strip()
            if line and not line.lower().startswith(("usage", "用法")):
                first = line
                break
        if not first and code != 0:
            code, out = query(list(prefix) + ["--help"], timeout=6)
            for line in out.splitlines():
                if line.strip():
                    first = line.strip()
                    break
        first = first.replace("Android Debug Bridge version", "ADB").strip()
        first = first.replace("fastboot version", "Fastboot").strip()
        return first[:70]

    def info(self) -> dict:
        return {
            "adb": self.adb, "fastboot": self.fastboot, "edl": self.edl,
        }

    @property
    def ready(self) -> bool:
        return self.adb.ok or self.fastboot.ok or self.edl.ok


# ---------------------------------------------------------------------- 执行器


class Runner:
    """异步命令执行器：单条前台命令 + 可并行后台任务（logcat / 录屏）。"""

    def __init__(self, app):
        self.app = app
        self._tasks: dict[int, tuple[subprocess.Popen, bool]] = {}
        self._lock = threading.Lock()
        self._seq = 0
        self._last = 0
        self.foreground_running = False

    # ---------------------------------------------------------- 执行
    def run(self, argv: Sequence[str], on_done: Callable[[int, str], None] | None = None,
            cwd: str | None = None, timeout: float | None = None,
            stdin_text: str | None = None, background: bool = False,
            label: str = "", quiet: bool = False) -> bool:
        if not argv:
            return False
        with self._lock:
            if self.foreground_running and not background:
                self.app.toast("已有命令正在执行，请先等待或点击“停止”", "warn")
                return False
            self._seq += 1
            task_id = self._seq
            self._last = task_id
            if not background:
                self.foreground_running = True
        if not background:
            self.app.console.set_running(True, label or "正在执行…")
        thread = threading.Thread(
            target=self._work, name=f"cmd-{task_id}", daemon=True,
            args=(task_id, list(argv), on_done, cwd, timeout, stdin_text, background, quiet))
        thread.start()
        return True

    def _work(self, task_id, argv, on_done, cwd, timeout, stdin_text, background, quiet):
        console = self.app.console
        started = time.time()
        output: list[str] = []
        code = -1
        if not quiet:
            console.command(fmt_cmd(argv))
        try:
            proc = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                cwd=cwd, env=base_env(),
                preexec_fn=os.setsid if os.name != "nt" else None,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except FileNotFoundError:
            console.log(f"找不到命令：{argv[0]}，请在“设置”中检查工具路径。", "err")
            self._finish(task_id, 127, "", on_done, started, background)
            return
        except Exception as exc:  # noqa: BLE001
            console.log(f"启动失败：{exc}", "err")
            self._finish(task_id, 1, "", on_done, started, background)
            return

        with self._lock:
            self._tasks[task_id] = (proc, background)
        if stdin_text is not None:
            try:
                proc.stdin.write(stdin_text)
                proc.stdin.close()
            except OSError:
                pass

        try:
            assert proc.stdout is not None
            for raw in proc.stdout:
                line = raw.rstrip("\r\n")
                output.append(line)
                if quiet:
                    continue
                if not line.strip():
                    continue
                console.log(line, self._classify(line))
                if timeout and (time.time() - started) > timeout:
                    self._kill(proc)
                    console.log("命令超时，已终止。", "warn")
                    break
            code = proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            self._kill(proc)
            try:
                code = proc.wait(timeout=2)
            except Exception:
                code = -9
        finally:
            with self._lock:
                self._tasks.pop(task_id, None)
            self._finish(task_id, code, "\n".join(output), on_done, started, background)

    @staticmethod
    def _classify(line: str) -> str:
        low = line.lower()
        if low.startswith("error") or "failed" in low or "cannot" in low or "no such" in low \
                or "unauthorized" in low or "not found" in low:
            return "err"
        if low.startswith("warning") or "warning:" in low:
            return "warn"
        if "okay" in low or low.startswith("finished") or "success" in low or "complete" in low:
            return "ok"
        return "out"

    def _finish(self, task_id, code, output, on_done, started, background):
        elapsed = time.time() - started
        if not background:
            self.app.console.set_running(False)
            if code == 0:
                self.app.console.log(f"✓ 完成 · 退出码 0 · {elapsed:.2f}s", "ok")
            else:
                self.app.console.log(f"✗ 结束 · 退出码 {code} · {elapsed:.2f}s", "err")
        with self._lock:
            if not background:
                self.foreground_running = False
        if on_done:
            self.app.post(lambda: on_done(code, output))

    # ---------------------------------------------------------- 取消
    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass

    def cancel(self, task_id: int | None = None, background_only: bool = False) -> None:
        with self._lock:
            if task_id is not None:
                entry = self._tasks.get(task_id)
                targets = [entry[0]] if entry else []
            else:
                targets = [p for p, bg in self._tasks.values()
                           if bg or not background_only]
        if not targets:
            return
        for proc in targets:
            self._kill(proc)
        self.app.console.log("已发送终止信号。", "warn")

    def cancel_background(self) -> None:
        self.cancel(background_only=True)

    @property
    def running(self) -> bool:
        with self._lock:
            return bool(self._tasks)
