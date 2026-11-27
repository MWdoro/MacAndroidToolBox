"""EDL 持久会话。

原理：调用 `edl server --tcpport=PORT`，由这个常驻进程完成一次 Sahara 握手 +
loader 加载，并持有 Firehose 连接；之后通过 localhost 上的 TCP 端口反复下发
命令（`printgpt:` / `r:分区,文件` / `w:分区,文件` / `e:分区` / `reset:`），
不再重复握手。

协议（见 edlclient/Library/utils.py: do_tcp_server）：
    客户端发送  "命令:参数1,参数2\\n"
    服务端返回  任意日志文本 + "<ACK>\\n" 或 "<NAK>\\n"
日志与 ACK 混在同一条流里，因此以 <ACK>/<NAK> 作为一次命令的结束标记。
"""

from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
from typing import Callable, Sequence

from .tools import Runner, base_env

# 可以通过持久会话执行的命令（参数格式固定、无额外选项）
SESSION_SAFE = {"printgpt", "r", "w", "e", "reset"}

STATE_TEXT = {
    "idle": "未连接",
    "starting": "连接中",
    "connected": "已连接",
    "error": "连接失败",
    "lost": "连接断开",
}


def build_command(args: Sequence[str]) -> str | None:
    """把 CLI 参数转成 edl server 的文本协议。"""
    if not args:
        return None
    cmd = args[0]
    rest = list(args[1:])
    if cmd == "printgpt":
        return "printgpt:"
    if cmd in ("r", "w") and len(rest) >= 2:
        return f"{cmd}:{rest[0]},{rest[1]}"
    if cmd == "e" and rest:
        return f"e:{rest[0]}"
    if cmd == "reset":
        return "reset:"
    return None


def _free_port(preferred: int = 1340) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    return 0


class EdlSession:
    """一个常驻的 edl server 进程 + 一条 TCP 控制连接。"""

    def __init__(self, app, on_state: Callable[[str, str], None] | None = None):
        self.app = app
        self.on_state = on_state
        self.proc: subprocess.Popen | None = None
        self.sock: socket.socket | None = None
        self.port = 0
        self.state = "idle"
        self.message = ""
        self.started_at = 0.0
        self.last_activity = 0.0
        self.loader_name = ""
        self.memory = "自动"
        self._io = threading.Lock()
        self._stop = threading.Event()
        self._lost_reported = False

    # ---------------------------------------------------------- 状态
    @property
    def connected(self) -> bool:
        return self.state == "connected"

    @property
    def busy(self) -> bool:
        return self._io.locked()

    def _set_state(self, state: str, message: str = "") -> None:
        self.state = state
        self.message = message
        if state not in ("connected", "starting"):
            self.started_at = 0.0
        if self.on_state:
            self.app.post(lambda s=state, m=message: self.on_state(s, m))

    def describe(self) -> str:
        return STATE_TEXT.get(self.state, self.state)

    # ---------------------------------------------------------- 建立
    def start(self, base_argv: Sequence[str], options: Sequence[str],
              loader_name: str = "", memory: str = "自动") -> bool:
        if self.state in ("starting", "connected"):
            self.app.toast("会话已存在，请先断开", "warn")
            return False
        if not base_argv:
            self.app.toast("未找到 edl，无法建立会话", "danger")
            return False
        port = _free_port()
        if not port:
            self.app.toast("找不到可用端口（1340-1359 均被占用）", "danger")
            return False
        self.port = port
        self.loader_name = loader_name
        self.memory = memory
        self._stop.clear()
        self._lost_reported = False
        argv = list(base_argv) + ["server", f"--tcpport={port}"] + list(options)
        self._set_state("starting", f"正在启动 edl server（端口 {port}）")
        self.app.console.command("[会话] " + " ".join(argv))
        threading.Thread(target=self._boot, args=(argv, port), daemon=True,
                         name="edl-session-boot").start()
        return True

    def _boot(self, argv: Sequence[str], port: int) -> None:
        try:
            proc = subprocess.Popen(
                list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                errors="replace", bufsize=1, env=base_env(),
                preexec_fn=os.setsid if os.name != "nt" else None,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except Exception as exc:  # noqa: BLE001
            message = f"启动失败：{exc}"
            self._set_state("error", message)
            self.app.post(lambda m=message: self.app.console.log(f"[会话] {m}", "err"))
            return
        self.proc = proc
        threading.Thread(target=self._pump_stdout, args=(proc,), daemon=True,
                         name="edl-session-log").start()

        sock = None
        deadline = time.time() + 60
        while time.time() < deadline:
            if self._stop.is_set():
                break
            if proc.poll() is not None:
                self._set_state("error", f"edl server 已退出（退出码 {proc.returncode}）")
                return
            try:
                sock = socket.create_connection(("localhost", port), timeout=2)
                break
            except OSError:
                time.sleep(0.4)
        if sock is None:
            self._stop.set()
            self._close_socket()
            self._kill_process()
            self._set_state("error", "连接超时：请确认设备处于 9008 模式、loader 与芯片匹配")
            return

        self.sock = sock
        self.sock.settimeout(10)
        self.started_at = time.time()
        self.last_activity = time.time()
        self._set_state("connected", f"127.0.0.1:{self.port}")
        self.app.post(lambda: self.app.console.log(
            f"[会话] 已建立持久 Firehose 会话，端口 {self.port}", "ok"))
        threading.Thread(target=self._watch, daemon=True, name="edl-session-watch").start()

    def _pump_stdout(self, proc: subprocess.Popen) -> None:
        try:
            assert proc.stdout is not None
            for raw in proc.stdout:
                line = raw.rstrip("\r\n")
                if not line.strip():
                    continue
                tag = Runner._classify(line)
                self.app.post(lambda l=line, t=tag: self.app.console.log(f"[edl] {l}", t))
        except Exception:
            pass

    def _watch(self) -> None:
        while not self._stop.is_set() and self.state == "connected":
            time.sleep(1.0)
            proc = self.proc
            if proc is not None and proc.poll() is not None and not self._lost_reported:
                self._lost_reported = True
                self._close_socket()
                self._set_state("lost", f"edl server 已退出（退出码 {proc.returncode}）")
                self.app.post(lambda: self.app.console.log("[会话] 连接已断开", "err"))
                return

    # ---------------------------------------------------------- 执行
    def run(self, args: Sequence[str], title: str = "", timeout: float | None = None) -> bool:
        cmd = build_command(args)
        if cmd is None:
            return False
        if not self.connected:
            self.app.toast("持久会话未建立", "warn")
            return False
        if any("," in str(a) for a in args):
            self.app.toast("参数中包含逗号，无法走会话协议，请用一次性命令", "warn")
            return False
        limit = timeout or (1800 if args[0] in ("r", "w") else 180)
        threading.Thread(target=self._exec, args=(cmd, title or cmd, limit),
                         daemon=True, name="edl-session-cmd").start()
        return True

    def _exec(self, cmd: str, title: str, timeout: float) -> None:
        console = self.app.console
        self.app.post(lambda: console.command(f"[会话] {cmd}"))
        self.app.post(lambda: console.set_status(f"会话执行中 · {title}", "accent"))
        started = time.time()
        ok, text = self._exchange(cmd, timeout)
        elapsed = time.time() - started
        self.last_activity = time.time()

        for line in text.splitlines():
            line = line.strip()
            if line:
                console.log(line, Runner._classify(line))

        if ok:
            self.app.post(lambda: console.log(f"✓ 会话命令完成 · {elapsed:.2f}s", "ok"))
        else:
            self.app.post(lambda: console.log(f"✗ 会话命令失败 · {elapsed:.2f}s", "err"))
        self.app.post(lambda: console.set_status("就绪", "muted"))

        if cmd.startswith("reset"):
            self.app.post(lambda: self.app.toast("设备已重置，会话结束", "ok"))
            self.stop("设备已重置")

    def _exchange(self, cmd: str, timeout: float) -> tuple[bool, str]:
        with self._io:
            if not self.sock:
                return False, "会话未连接"
            try:
                self.sock.settimeout(min(30, timeout))
                self.sock.sendall((cmd + "\n").encode("utf-8"))
                buf = b""
                deadline = time.time() + timeout
                while time.time() < deadline:
                    try:
                        chunk = self.sock.recv(8192)
                    except socket.timeout:
                        buf += "\n[超时] 等待设备响应超时".encode("utf-8")
                        break
                    if not chunk:
                        break
                    buf += chunk
                    if b"<ACK>" in buf or b"<NAK>" in buf:
                        break
                text = buf.decode("utf-8", "replace")
                ok = "<ACK>" in text
                for token in ("<ACK>\n", "<ACK>", "<NAK>\n", "<NAK>"):
                    text = text.replace(token, "")
                if not ok and "超时" not in text:
                    text += "\n[错误] 设备返回 NAK"
                if not ok:
                    # 协议已不同步，主动断开避免误操作
                    self.app.post(lambda: self.app.console.log(
                        "[会话] 命令未确认，会话已关闭以防状态不同步", "warn"))
                    self.stop("命令未确认")
                return ok, text
            except OSError as exc:
                self._close_socket()
                self._set_state("lost", f"连接异常：{exc}")
                return False, f"[错误] {exc}"

    # ---------------------------------------------------------- 关闭
    def _close_socket(self) -> None:
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        self.sock = None

    def _kill_process(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None or proc.poll() is not None:
            return
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), 15)
            else:
                proc.terminate()
            proc.wait(timeout=4)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:
                pass

    def stop(self, reason: str = "") -> None:
        self._stop.set()
        self._close_socket()
        self._kill_process()
        if self.state != "idle":
            message = reason or "会话已关闭"
            self._set_state("idle", message)
            self.port = 0
            self.app.post(lambda: self.app.console.log(f"[会话] {message}", "dim"))
