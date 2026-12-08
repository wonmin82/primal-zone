"""Codex와 독립적으로 검사를 기다리고 소유 실행 결과만 보존한다."""

import contextlib
import ctypes
import json
import math
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import codex_watch_ci as ci
import codex_watch_store as store
from codex_watch_fingerprint import snapshot as source_snapshot

read_json = store.read_json
job_directory = store.job_directory

TERMINAL = {"PASSED", "FAILED", "CANCELLED", "TIMED_OUT", "STALE", "INTERRUPTED", "ERROR"}
ACTIVE = {"STARTING", "RUNNING", "UNKNOWN"}
JOB_PATTERN = re.compile(r"[0-9a-f]{32}")
REPO_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
def atomic_json(path, value):
    """완성되지 않은 JSON을 독자가 관측하지 않도록 같은 디렉터리에서 교체한다."""
    path = Path(path)
    temporary = path.with_name(".tmp-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def windows_kernel():
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "OpenProcess": ([w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
        "CloseHandle": ([w.HANDLE], w.BOOL),
        "GetCurrentProcess": ([], w.HANDLE),
        "GetProcessTimes": ([w.HANDLE, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID], w.BOOL),
        "GetExitCodeProcess": ([w.HANDLE, w.LPVOID], w.BOOL),
        "CreateJobObjectW": ([w.LPVOID, w.LPCWSTR], w.HANDLE),
        "SetInformationJobObject": ([w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD], w.BOOL),
        "QueryInformationJobObject": ([w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPVOID], w.BOOL),
        "AssignProcessToJobObject": ([w.HANDLE, w.HANDLE], w.BOOL),
        "IsProcessInJob": ([w.HANDLE, w.HANDLE, w.LPVOID], w.BOOL),
        "TerminateProcess": ([w.HANDLE, w.UINT], w.BOOL),
    }
    for name, (arguments, result) in signatures.items():
        getattr(kernel, name).argtypes = arguments
        getattr(kernel, name).restype = result
    return kernel


def process_identity(pid, *, deadline=None):
    """PID 재사용을 시작 시각으로 구분한다. 확인할 수 없으면 살아 있다고 추정하지 않는다."""
    timeout = process_probe_timeout(deadline)
    try:
        if os.name == "nt":
            from ctypes import wintypes
            kernel = windows_kernel()
            handle = kernel.OpenProcess(0x1000, False, pid)
            if not handle:
                return None
            try:
                creation, exit_time, user, system = (wintypes.FILETIME() for _ in range(4))
                if not kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time),
                                              ctypes.byref(system), ctypes.byref(user)):
                    return None
                code = wintypes.DWORD()
                if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:
                    return None
                return f"{creation.dwHighDateTime}:{creation.dwLowDateTime}"
            finally:
                kernel.CloseHandle(handle)
        if sys.platform.startswith("linux"):
            info = linux_process(pid)
            return info[2] if info is not None and info[0] not in {"Z", "X", "x"} else None
        result = subprocess.run(["ps", "-p", str(pid), "-o", "lstart=", "-o", "stat="],
                                capture_output=True, text=True, timeout=timeout, check=False)
        text = result.stdout.strip()
        return text.rsplit(None, 1)[0] if result.returncode == 0 and text and "Z" not in text.split()[-1] else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def identity_alive(pid, identity, *, deadline=None):
    return isinstance(pid, int) and bool(identity) and process_identity(pid, deadline=deadline) == identity


def process_probe_timeout(deadline):
    timeout = 2 if deadline is None else min(2, deadline - time.monotonic())
    if timeout <= 0:
        raise TimeoutError("프로세스 소유권 확인 예산이 소진되었습니다.")
    return timeout


def validate_saved_request(request):
    """정상 JSON이라도 허용된 검사 외 명령으로 변조/손상된 요청은 실행하지 않는다."""
    for name in ("repository", "python", "job_id", "nonce", "reservation_key"):
        if not isinstance(request.get(name), str) or not request[name]:
            raise ValueError("저장 요청 필수 식별 정보 누락")
    if type(request.get("schema_version")) is not int or request["schema_version"] != 1:
        raise ValueError("지원하지 않는 요청 저장 버전입니다.")
    identity = request.get("checkout_identity")
    if not isinstance(identity, dict) or identity.get("checkout") != request["repository"]:
        raise ValueError("Execution checkout 식별 정보 오류")
    if not JOB_PATTERN.fullmatch(request.get("job_id", "")) or not JOB_PATTERN.fullmatch(request.get("nonce", "")):
        raise ValueError("Job 식별자 오류")
    if not re.fullmatch(r"[0-9a-f]{64}", request.get("reservation_key", "")):
        raise ValueError("등록 식별자 오류")
    if not all(isinstance(request.get(name), (int, float)) and math.isfinite(request[name]) and request[name] > 0
               for name in ("timeout", "ready_timeout", "ready_deadline")):
        raise ValueError("저장된 Timeout 오류")
    if request.get("thread") is not None and (not isinstance(request["thread"], str) or not request["thread"]
            or len(request["thread"]) > 200 or request["thread"].startswith("-") or any(ord(c) < 32 for c in request["thread"])):
        raise ValueError("저장된 알림 대상 오류")
    if request.get("kind") == "local":
        baseline = request.get("baseline")
        if not isinstance(baseline, dict) or baseline.get("repository") != request["repository"]:
            raise ValueError("저장된 검증 기준 누락")
        if not isinstance(baseline.get("head"), str) or not re.fullmatch(r"[0-9a-f]{40}", baseline["head"]):
            raise ValueError("저장된 Git HEAD 오류")
        if not isinstance(baseline.get("fingerprint"), str) or not re.fullmatch(r"[0-9a-f]{64}", baseline["fingerprint"]):
            raise ValueError("저장된 소스 지문 오류")
        if not isinstance(baseline.get("source_files"), int) or baseline["source_files"] < 0 or baseline.get("branch") is not None and not isinstance(baseline["branch"], str):
            raise ValueError("저장된 소스/브랜치 정보 오류")
        command, labels = request.get("command"), request.get("labels")
        if command not in {"test", "smoke", "smoke-full"} or not isinstance(labels, list):
            raise ValueError("허용되지 않은 저장 검사 명령")
        if any(not isinstance(label, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", label) for label in labels):
            raise ValueError("저장된 테스트 label 오류")
        parallel = request.get("parallel")
        if parallel is not None and (not isinstance(parallel, int) or parallel < 1):
            raise ValueError("저장된 parallel 오류")
        if command != "test" and (labels or parallel is not None or request.get("reverse")):
            raise ValueError("저장된 검사 인자 오류")
    elif request.get("kind") == "ci":
        ci.validate_target(request["ci_target"])
    else:
        raise ValueError("저장된 검사 종류 오류")
    store.validate_reservation_key(request)



class WindowsJob:
    """Worker와 그 자손만 포함하는 kill-on-close Job Object. 다른 프로세스 검색/종료 없음."""

    def __init__(self, *, assign_self=True):
        from ctypes import wintypes

        class BASIC(ctypes.Structure):
            _fields_ = [("ProcessTime", ctypes.c_int64), ("JobTime", ctypes.c_int64),
                        ("Flags", wintypes.DWORD), ("MinWS", ctypes.c_size_t),
                        ("MaxWS", ctypes.c_size_t), ("Active", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("Priority", wintypes.DWORD),
                        ("Scheduling", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOps", "WriteOps", "OtherOps", "ReadBytes", "WriteBytes", "OtherBytes")]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("IO", IO), ("ProcessMemory", ctypes.c_size_t),
                        ("JobMemory", ctypes.c_size_t), ("PeakProcess", ctypes.c_size_t), ("PeakJob", ctypes.c_size_t)]

        self.kernel = windows_kernel()
        self.handle = self.kernel.CreateJobObjectW(None, None)
        info = EXTENDED()
        info.Basic.Flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "소유 Job Object 생성 실패")
        try:
            if not self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise OSError(ctypes.get_last_error(), "소유 Job Object 초기화 실패")
            if assign_self:
                self.assign(self.kernel.GetCurrentProcess())
        except BaseException:
            self.close()
            raise

    def assign(self, process_handle):
        if not self.kernel.AssignProcessToJobObject(self.handle, process_handle):
            raise OSError(ctypes.get_last_error(), "소유 Job Object 할당 실패")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def children(self):
        # QueryInformationJobObject의 process ID list는 pointer-width 정수다.
        buffer = ctypes.create_string_buffer(8 + 4096 * ctypes.sizeof(ctypes.c_size_t))
        if not self.kernel.QueryInformationJobObject(self.handle, 3, buffer, len(buffer), None):
            raise OSError(ctypes.get_last_error(), "소유 프로세스 목록 확인 실패")
        count = ctypes.c_uint32.from_buffer(buffer, 4).value
        values = (ctypes.c_size_t * count).from_buffer(buffer, 8)
        return [int(pid) for pid in values if pid != os.getpid()]

    def cleanup(self, deadline):
        while time.monotonic() < deadline:
            children = self.children()
            if not children:
                return True
            for pid in children:
                handle = self.kernel.OpenProcess(0x0001 | 0x1000, False, pid)
                if handle:
                    try:
                        member = ctypes.c_int()
                        if self.kernel.IsProcessInJob(handle, self.handle, ctypes.byref(member)) and member.value:
                            self.kernel.TerminateProcess(handle, 1)
                    finally:
                        self.kernel.CloseHandle(handle)
            time.sleep(0.01)
        return not self.children()


class StopRequested(Exception):
    def __init__(self, state):
        self.state = state


def subreaper_setting(enabled=None):
    if not sys.platform.startswith("linux"):
        return None
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    if enabled is None:
        current = ctypes.c_int()
        code = libc.prctl(37, ctypes.addressof(current), 0, 0, 0)  # PR_GET_CHILD_SUBREAPER
    else:
        code = libc.prctl(36, int(enabled), 0, 0, 0)  # PR_SET_CHILD_SUBREAPER
    if code != 0:
        raise OSError(ctypes.get_errno(), "소유 자손 입양 설정 확인 실패")
    return bool(current.value) if enabled is None else None


def enable_subreaper():
    subreaper_setting(True)


def linux_process(pid):
    """프로세스가 보이지 않을 때 pidfd로 실제 PID 부재를 확인한다."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_bytes()
    except FileNotFoundError as error:
        try:
            descriptor = os.pidfd_open(pid)
        except ProcessLookupError:
            return None
        os.close(descriptor)
        raise PermissionError("실행 중인 프로세스의 /proc 식별 정보를 읽을 수 없습니다.") from error
    end = stat.rfind(b")")
    fields = stat[end + 2:].split()
    if end < 0 or len(fields) < 20 or not fields[19].isdigit():
        raise ValueError("Linux 프로세스 식별 정보 형식 오류")
    return fields[0].decode("ascii"), int(fields[1]), fields[19].decode("ascii")


def linux_observation(pid, identity):
    try:
        info = linux_process(pid)
    except (OSError, ValueError):
        return "UNKNOWN", None
    if info is None:
        return "EXITED", None
    if not identity:
        return "UNKNOWN", info
    if info[2] != identity:
        return "REPLACED", info
    return ("EXITED" if info[0] in {"Z", "X", "x"} else "MATCHED"), info


class LinuxTree:
    """Linux의 직접 자식과 Subreaper가 인수한 자손을 추적한다."""

    def __init__(self):
        self.known = {}
        self.excluded = {}

    @staticmethod
    def direct_children(pid, deadline):
        children = set()
        for task in Path(f"/proc/{pid}/task").iterdir():
            process_probe_timeout(deadline)
            try:
                children.update(int(child) for child in (task / "children").read_bytes().split())
            except FileNotFoundError:
                # 종료된 스레드만 건너뛴다. 살아 있는 스레드의 조회 실패는 미확인이다.
                try:
                    task.stat()
                except FileNotFoundError:
                    continue
                raise
        return children

    def prepare(self, deadline):
        # 실행마다 직접 자식을 새로 구분한다. 이전 명령의 자손 정리 실패 후에는
        # Execution이 새 명령을 시작하지 않는다.
        if not (hasattr(os, "pidfd_open") and hasattr(os, "P_PIDFD") and hasattr(signal, "pidfd_send_signal")):
            raise OSError("Linux 프로세스 정리에 pidfd가 필요합니다.")
        pid = str(os.getpid())
        if (os.readlink("/proc/self") != pid
                or next((line.split()[1:] for line in Path("/proc/self/status").read_bytes().splitlines()
                         if line.startswith(b"NSpid:")), []) != [pid.encode("ascii")]):
            raise RuntimeError("/proc PID 네임스페이스가 실행 프로세스와 일치하지 않습니다.")
        descriptor = os.pidfd_open(os.getpid())
        os.close(descriptor)
        for pid in self.direct_children(os.getpid(), deadline):
            process_probe_timeout(deadline)
            try:
                self.excluded[pid] = os.pidfd_open(pid)
            except ProcessLookupError:
                self.excluded[pid] = None
        if not self.excluded:
            # 빈 /proc 목록만으로 실행 전 다른 자식의 부재를 확정하지 않는다.
            try:
                os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                return
            raise RuntimeError("실행 전 기존 자식 프로세스를 식별하지 못했습니다.")

    @staticmethod
    def handle_exited(descriptor):
        poll = select.poll()
        poll.register(descriptor, select.POLLIN)
        return bool(poll.poll(0))

    def observe(self, process, deadline):
        root = os.getpid()
        running = process.poll() is None
        queue = [root, *self.known]
        seen = set()
        verified = True
        while queue:
            process_probe_timeout(deadline)
            parent = queue.pop()
            if parent in seen:
                continue
            seen.add(parent)
            if parent != root:
                identity, descriptor = self.known[parent]
                state, _ = linux_observation(parent, identity)
                if state != "MATCHED":
                    verified &= state != "UNKNOWN"
                    continue
            try:
                children = self.direct_children(parent, deadline)
            except (OSError, ValueError):
                verified = False
                continue
            for pid in children:
                process_probe_timeout(deadline)
                excluded = self.excluded.get(pid)
                if excluded is not None and not self.handle_exited(excluded):
                    continue
                if pid in self.known:
                    continue
                if parent == root and self.excluded and (pid != process.pid or not running):
                    # 다른 직접 자식이 있었으면 미관측 입양 자손의 출처를 단정할 수 없다.
                    verified = False
                    continue
                try:
                    enrolled = self.enroll(pid, parent, None if parent == root else descriptor)
                except (OSError, ValueError):
                    verified = False
                    continue
                if enrolled:
                    queue.append(pid)
        return verified

    def enroll(self, pid, parent, parent_descriptor):
        try:
            descriptor = os.pidfd_open(pid)
        except ProcessLookupError:
            return False
        try:
            info = linux_process(pid)
            if info is None or info[1] != parent:
                return False
            if parent_descriptor is not None and self.handle_exited(parent_descriptor):
                return False
            self.known[pid] = (info[2], descriptor)
            descriptor = None
            return True
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def forget(self, pid):
        _, descriptor = self.known.pop(pid)
        os.close(descriptor)

    def dispose(self):
        for pid in list(self.known):
            self.forget(pid)
        for descriptor in self.excluded.values():
            if descriptor is not None:
                os.close(descriptor)
        self.excluded.clear()

    @staticmethod
    def terminate(pid, identity, descriptor):
        if linux_observation(pid, identity)[0] == "MATCHED":
            try:
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            except OSError:
                pass

    def cleanup(self, process, deadline):
        quiet = False
        while time.monotonic() < deadline:
            already_reaped = process.poll() is not None
            try:
                verified = self.observe(process, deadline)
            except TimeoutError:
                return False
            tracked = bool(self.known)
            for pid, (identity, descriptor) in list(self.known.items()):
                if time.monotonic() >= deadline:
                    return False
                state, info = linux_observation(pid, identity)
                if state == "REPLACED" or state == "EXITED" and info is None:
                    self.forget(pid)
                elif state == "MATCHED":
                    self.terminate(pid, identity, descriptor)
                elif (state == "EXITED" and info[1] == os.getpid()
                      and (pid != process.pid or process.poll() is not None)):
                    # pidfd에 연결된 입양 자손만 회수한다. WNOHANG의 None과 ECHILD는 회수가 아니다.
                    try:
                        reaped = os.waitid(os.P_PIDFD, descriptor, os.WEXITED | os.WNOHANG)
                    except ChildProcessError:
                        continue
                    if reaped is not None and reaped.si_pid == pid:
                        self.forget(pid)
            if verified and process.poll() is not None and not self.known:
                try:
                    # /proc의 children 목록은 종료 경합에서 누락될 수 있다.
                    exited = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                except ChildProcessError:
                    return True
                # 빈 /proc 관측 중 다른 회수자가 자손의 종료를 숨길 수 없는 경우만 인정한다.
                confirmed = (self.excluded and already_reaped and not tracked and exited is None
                             and signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
                             and len(list(Path("/proc/self/task").iterdir())) == 1)
                if confirmed and quiet:
                    return True
                quiet = bool(confirmed)
            else:
                quiet = False
            time.sleep(min(0.01, max(0, deadline - time.monotonic())))
        return False


def group_processes(deadline=None):
    """macOS 공통 ps의 PID/PPID/PGID만 사용하고 Session은 getsid로 확인한다."""
    args = ["ps", "-axo", "pid=,ppid=,pgid=,stat="]
    timeout = process_probe_timeout(deadline)
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as query:
        try:
            value, _ = query.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            query.kill()
            query.communicate()
            raise
        if query.returncode:
            raise subprocess.CalledProcessError(query.returncode, args)
    return [(int(pid), int(parent), int(group), state)
            for pid, parent, group, state in (line.split() for line in value.splitlines() if line.strip())
            if int(pid) != query.pid]


def boundary_from_environment(environment=None):
    """환경변수뿐 아니라 살아 있는 anchor와 현재 Session/Group이 일치해야 상속한다."""
    environment = os.environ if environment is None else environment
    if sys.platform != "darwin" or not environment.get("PRIMAL_CODEX_WATCH_BOUNDARY"):
        return None
    path = Path(environment["PRIMAL_CODEX_WATCH_BOUNDARY"])
    if (not path.is_absolute() or len(path.parents) < 5 or path.name != "boundary.json"
            or not re.fullmatch(r"execution-[0-9a-f]{32}", path.parent.name)
            or not JOB_PATTERN.fullmatch(path.parents[1].name)
            or path.parents[2].name != "codex-watch" or path.parents[3].name != "work"
            or path.resolve() != path
            or any(item.is_symlink() or item.is_junction() for item in [path, *path.parents])):
        raise RuntimeError("감시기 Smoke 경계 파일 경로 오류")
    value = read_json(path)
    nonce = value.get("nonce")
    environment_nonce = environment.get("PRIMAL_CODEX_WATCH_NONCE")
    job_directory = path.parents[1]
    request = read_json(job_directory / "request.json")
    validate_saved_request(request)
    checkout = Path(request["repository"])
    execution_identity = store.checkout_identity(checkout)
    store.validate_request_location(checkout, job_directory, request)
    if (execution_identity != request["checkout_identity"]
            or not Path.cwd().resolve().is_relative_to(checkout)
            or not store.owns_reservation(job_directory, request)
            or value.get("request_nonce") != request["nonce"]
            or value.get("checkout_identity") != execution_identity
            or value.get("repository") != str(checkout)
            or request["job_id"] != job_directory.name
            or value.get("job_id") != path.parents[1].name or value.get("execution_id") != path.parent.name
            or not isinstance(nonce, str) or not JOB_PATTERN.fullmatch(nonce)
            or not isinstance(environment_nonce, str) or not JOB_PATTERN.fullmatch(environment_nonce)
            or nonce != environment_nonce
            or value.get("pgid") != value.get("anchor_pid")
            or value.get("sid") != value.get("anchor_pid")
            or os.getpgid(0) != value["pgid"] or os.getsid(0) != value["sid"]
            or not identity_alive(value["anchor_pid"], value.get("anchor_identity"))
            or not identity_alive(value["worker_pid"], value.get("worker_identity"))):
        raise RuntimeError("감시기 Smoke Session/Process Group 소유 경계 불일치")
    return value


def clean_anchored_group(anchor, owned, deadline):
    """anchor가 살아 있는 동안만 그룹에 TERM, 나머지는 검증한 PID별 강제 종료한다."""
    if not owned():
        return False
    os.killpg(anchor, signal.SIGTERM)  # anchor는 TERM handler로 생존한다.
    while time.monotonic() < deadline:
        if not owned():
            return False
        members = [(pid, process_identity(pid, deadline=deadline)) for pid, _, pgid, state in group_processes(deadline)
                   if pgid == anchor and pid != anchor and "Z" not in state]
        if not members:
            return True
        for pid, identity in members:
            if identity is None:
                continue  # 조회 사이에 종료한 멤버는 살아 있다고 추정하지 않는다.
            try:
                if (not owned() or not identity_alive(pid, identity, deadline=deadline)
                        or os.getpgid(pid) != anchor or os.getsid(pid) != anchor):
                    return False
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.01)
    return False


def run_supervisor(path):
    """명령이 먼저 끝나도 그룹 리더를 유지하는 일회성 macOS 실행 경계."""
    path = Path(path)
    config = read_json(path / "command.json")
    anchor = os.getpid()
    deadline = config["deadline"]
    if (deadline is not None and time.monotonic() >= deadline
            or config["honour_cancel"] and (path.parent / "cancel").exists()):
        return
    if os.getpgid(0) != anchor or os.getsid(0) != anchor:
        raise RuntimeError("Supervisor의 새 Session/Group 생성 실패")
    signal.signal(signal.SIGTERM, lambda *_: None)
    boundary = {**config["boundary"], "anchor_pid": anchor, "anchor_identity": process_identity(anchor, deadline=deadline),
                "pgid": anchor, "sid": anchor}
    if not boundary["anchor_identity"]:
        raise RuntimeError("Supervisor 시작 identity 확인 실패")
    atomic_json(path / "boundary.json", boundary)
    environment = {**command_environment(config["args"]),
                   "PRIMAL_CODEX_WATCH_BOUNDARY": str(path / "boundary.json"),
                   "PRIMAL_CODEX_WATCH_NONCE": boundary["nonce"]}
    process = None
    release = path / "release"
    if (not release.exists() and os.getppid() == boundary["worker_pid"]
            and (deadline is None or time.monotonic() < deadline)
            and not (config["honour_cancel"] and (path.parent / "cancel").exists())):
        try:
            process = subprocess.Popen(config["args"], cwd=config["repository"], env=environment,
                                       stdin=subprocess.DEVNULL)
        except OSError:
            atomic_json(path / "exit.json", {"nonce": boundary["nonce"], "error": "검사 실행 파일 시작 실패"})
    reported = process is None
    while True:
        if not reported and process.poll() is not None:
            atomic_json(path / "exit.json", {"nonce": boundary["nonce"], "exit_code": process.returncode})
            reported = True
        orphaned = os.getppid() != boundary["worker_pid"]
        if release.exists() or orphaned:
            deadline = read_json(release)["deadline"] if release.exists() else time.monotonic() + 15
            if not clean_anchored_group(anchor, lambda: os.getpgid(0) == anchor and os.getsid(0) == anchor,
                                        deadline):
                raise RuntimeError("Supervisor의 소유 그룹 정리 미확인")
            if not reported:
                code = process.wait(timeout=max(0, deadline - time.monotonic()))
                atomic_json(path / "exit.json", {"nonce": boundary["nonce"], "exit_code": code})
            return
        time.sleep(0.02)


class MacGroup:
    """살아 있는 Supervisor를 reap 전까지 유지하여 PGID 재사용을 차단한다."""

    def __init__(self, directory, request, args, stdout, stderr, *, deadline=None, honour_cancel=False):
        self.path = directory / ("execution-" + uuid.uuid4().hex)
        self.path.mkdir()
        self.boundary = {"repository": request["repository"], "job_id": request["job_id"],
                         "execution_id": self.path.name, "nonce": uuid.uuid4().hex,
                         "worker_pid": os.getpid(), "worker_identity": process_identity(os.getpid(), deadline=deadline),
                         "request_nonce": request.get("nonce"), "checkout_identity": request.get("checkout_identity")}
        atomic_json(self.path / "command.json", {"repository": request["repository"], "args": args,
                                                 "boundary": self.boundary, "deadline": deadline,
                                                 "honour_cancel": honour_cancel})
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--supervisor", str(self.path)],
                                        cwd=request["repository"], start_new_session=True,
                                        stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
        self.escaped = False
        try:
            self.identity = process_identity(self.process.pid, deadline=deadline)
        except TimeoutError:
            # 이미 생성한 Supervisor를 호출자의 정리 경계에 남긴다.
            self.identity = None

    def owned(self, deadline=None):
        try:
            return (self.process.poll() is None and identity_alive(self.process.pid, self.identity, deadline=deadline)
                    and os.getpgid(self.process.pid) == self.process.pid
                    and os.getsid(self.process.pid) == self.process.pid)
        except ProcessLookupError:
            return False

    def observe(self, deadline=None):
        if not self.owned(deadline):
            raise RuntimeError("Supervisor 소유권/생존 확인 실패")
        entries = group_processes(deadline)
        parents = {self.process.pid}
        while True:
            found = {pid for pid, parent, _, state in entries if parent in parents and "Z" not in state}
            if found <= parents:
                break
            parents |= found
        for pid, _, pgid, state in entries:
            if pid in parents and "Z" not in state:
                try:
                    if pgid != self.process.pid or os.getsid(pid) != self.process.pid:
                        self.escaped = True
                        raise RuntimeError("소유 검사 자손의 예상하지 못한 Session/Group 이탈")
                except ProcessLookupError:
                    pass

    def result(self):
        path = self.path / "exit.json"
        if not path.exists():
            return None
        value = read_json(path)
        if value.get("nonce") != self.boundary["nonce"]:
            raise RuntimeError("Supervisor 종료 결과 소유 정보 불일치")
        if "error" in value:
            raise RuntimeError(value["error"])
        if not isinstance(value.get("exit_code"), int):
            raise RuntimeError("검사 종료 코드 누락")
        return value["exit_code"]

    def cleanup(self, deadline):
        if self.process.poll() == 0 and not (self.path / "boundary.json").exists():
            return True  # 명령을 만들기 전에 기한 또는 취소를 확인한 Supervisor
        if not self.owned(deadline):
            return False
        # 생성 책임을 가진 Supervisor가 마지막 생성 이후 그룹을 정리한다.
        atomic_json(self.path / "release", {"deadline": deadline})
        try:
            self.process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            return False
        return not self.escaped and self.process.returncode == 0


class Execution:
    def __init__(self, directory, request, windows_job=None, *, honour_cancel=True, gate_windows=False,
                 diagnose_cleanup=False):
        self.directory, self.request, self.windows_job = directory, request, windows_job
        self.deadline = time.monotonic() + request["timeout"]
        self.process = None
        self.cleanup_verified = True
        self.tree = LinuxTree() if sys.platform.startswith("linux") else None
        self.last_exit_code = None
        self.honour_cancel = honour_cancel
        self.mac_group = None
        self.gate_windows = gate_windows
        self.cleanup_remaining = 15.0
        self.diagnose_cleanup = diagnose_cleanup
        self.cleanup_diagnostic = None

    def check_cancel(self):
        if self.honour_cancel and (self.directory / "cancel").exists():
            raise StopRequested("CANCELLED")

    def check(self):
        self.check_cancel()
        if time.monotonic() >= self.deadline:
            raise StopRequested("TIMED_OUT")

    def unverified_cleanup(self, process, deadline, cause, cleanup_error):
        """과거 관측과 미확인 범위만 남긴다. 추적 핸들을 사용해 새 조회를 시작하지 않는다."""
        return {
            "execution_id": self.directory.name,
            "repository": self.request["repository"],
            "platform": sys.platform,
            "cleanup_verified": False,
            "cleanup_deadline_reached": time.monotonic() >= deadline,
            "execution_error": diagnostic_error(cause),
            "cleanup_error": diagnostic_error(cleanup_error),
            "direct_child": None if process is None else {
                "pid": process.pid, "popen_returncode": process.returncode,
            },
            "enrolled_linux_processes": [] if self.tree is None else [
                {"pid": pid, "starttime": identity}
                for pid, (identity, _) in self.tree.known.items()
            ],
            "remaining_processes": "UNVERIFIED",
        }


    def cleanup(self, cause=None):
        if not self.cleanup_verified:
            return False
        if self.mac_group is None and self.process is None:
            return True
        started = time.monotonic()
        deadline = started + self.cleanup_remaining
        self.cleanup_verified = False
        process = self.mac_group.process if self.mac_group is not None and self.diagnose_cleanup else self.process
        cleanup_error = None
        try:
            if self.mac_group is not None:
                self.cleanup_verified = self.mac_group.cleanup(deadline)
                group, self.mac_group = self.mac_group, None
                if self.cleanup_verified:
                    exit_code = group.result()
                    if type(exit_code) is int:
                        self.last_exit_code = exit_code
            elif self.windows_job:
                if self.windows_job.cleanup(deadline):
                    self.process.wait(timeout=max(0, deadline - time.monotonic()))
                    self.last_exit_code = self.process.returncode
                    self.cleanup_verified = True
            elif self.tree is not None:
                self.cleanup_verified = self.tree.cleanup(self.process, deadline)
                self.last_exit_code = self.process.returncode
            if self.cleanup_verified and self.process is not None:
                for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
                    if stream is not None:
                        stream.close()
                self.process = None
            return self.cleanup_verified
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            cleanup_error = error
            raise
        finally:
            try:
                if self.diagnose_cleanup and not self.cleanup_verified:
                    self.cleanup_diagnostic = self.unverified_cleanup(process, deadline, cause, cleanup_error)
            finally:
                if self.tree is not None:
                    self.tree.dispose()
                self.cleanup_remaining = max(0, self.cleanup_remaining - (time.monotonic() - started))

    def run(self, args, *, capture=False):
        self.check()
        if sys.platform == "darwin":
            return self.run_mac(args, capture=capture)
        with (self.directory / "output.log").open("ab") as output:
            options = {"start_new_session": True} if os.name != "nt" else {}
            command = [sys.executable, str(Path(__file__).resolve()), "--windows-query", *args] if self.gate_windows else args
            try:
                if self.tree is not None:
                    self.tree.prepare(self.deadline)
                elif self.windows_job is None:
                    raise RuntimeError("지원하는 소유 프로세스 정리 경계가 없습니다.")
                self.check()
                self.process = subprocess.Popen(command, cwd=self.request["repository"],
                                                stdin=subprocess.PIPE if self.gate_windows else subprocess.DEVNULL,
                                                stdout=subprocess.PIPE if capture else output,
                                                stderr=subprocess.PIPE if capture else subprocess.STDOUT,
                                                env=command_environment(args), close_fds=True, **options)
            except BaseException:
                if self.tree is not None:
                    self.tree.dispose()
                raise
            try:
                if self.gate_windows:
                    try:
                        self.windows_job.assign(int(self.process._handle))
                    except OSError:
                        # Query host has not received permission to create descendants.
                        self.process.kill()
                        raise
                    self.check()
                    self.process.stdin.write(b"1")
                    self.process.stdin.close()
                    self.process.stdin = None
                while True:
                    self.check()
                    if self.tree is not None:
                        try:
                            self.tree.observe(self.process, self.deadline)
                        except TimeoutError:
                            self.check()
                            raise
                    try:
                        stdout, stderr = self.process.communicate(timeout=0.03)
                        code = self.process.returncode
                        self.last_exit_code = code
                        break
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException as error:
                self.cleanup(error)
                raise
            if not self.cleanup():
                raise RuntimeError("소유 자식 프로세스 정리를 확인하지 못했습니다.")
            return code, stdout or b"", stderr or b""

    def run_mac(self, args, *, capture=False):
        # Supervisor가 보유하는 출력 핸들은 파이프 대신 파일을 사용한다.
        token = uuid.uuid4().hex
        stdout_path, stderr_path = self.directory / (token + ".stdout"), self.directory / (token + ".stderr")
        group = None
        try:
            with contextlib.ExitStack() as streams:
                if capture and self.diagnose_cleanup:
                    # 조회 응답은 실패 경계 보존 시에도 이름 있는 파일로 남기지 않는다.
                    output = streams.enter_context(tempfile.TemporaryFile(dir=self.directory))
                    error = streams.enter_context(tempfile.TemporaryFile(dir=self.directory))
                else:
                    output = streams.enter_context((stdout_path if capture else self.directory / "output.log").open("ab"))
                    error = streams.enter_context(stderr_path.open("ab")) if capture else subprocess.STDOUT
                self.check()
                group = self.mac_group = MacGroup(self.directory, self.request, args, output, error,
                                                  deadline=self.deadline, honour_cancel=self.honour_cancel)
                try:
                    while True:
                        self.check()
                        try:
                            group.observe(self.deadline)
                        except (TimeoutError, RuntimeError, subprocess.TimeoutExpired):
                            self.check()
                            raise
                        code = group.result()
                        if code is not None:
                            self.last_exit_code = code
                            break
                        time.sleep(0.02)
                except BaseException as failure:
                    self.cleanup(failure)
                    raise
                if not self.cleanup():
                    raise RuntimeError("macOS 소유 Process Group 정리 미확인")
                if capture and self.diagnose_cleanup:
                    output.seek(0)
                    error.seek(0)
                    return code, output.read(), error.read()
            return code, stdout_path.read_bytes() if capture else b"", stderr_path.read_bytes() if capture else b""
        finally:
            if capture and self.cleanup_verified:
                stdout_path.unlink(missing_ok=True)
                stderr_path.unlink(missing_ok=True)
                if group is not None:
                    shutil.rmtree(group.path)


def command_environment(args):
    environment = os.environ.copy()
    if Path(args[0]).name.lower() in {"git", "git.exe"}:
        git_context = {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                       "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                       "GIT_NAMESPACE", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"}
        environment = {key: value for key, value in environment.items()
                       if key.upper() not in git_context
                       and not key.upper().startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    return {**environment, "PYTHONUTF8": "1", "GH_PROMPT_DISABLED": "1",
            "GH_NO_UPDATE_NOTIFIER": "1", "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
            "GIT_TERMINAL_PROMPT": "0"}


def call_bounded(execution, args, timeout):
    deadline = execution.deadline
    execution.deadline = min(deadline, time.monotonic() + timeout)
    try:
        return execution.run(args, capture=True)
    except StopRequested as error:
        if error.state != "TIMED_OUT" or not execution.cleanup_verified:
            raise
        raise TimeoutError("개별 명령 시간 제한 초과") from error
    finally:
        execution.deadline = deadline


def snapshot(execution, deadline=None):
    request = execution.request
    deadline = min(execution.deadline, deadline if deadline is not None else execution.deadline)

    def git(args, limit):
        code, stdout, stderr = call_bounded(execution, args, limit - time.monotonic())
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    return source_snapshot(Path(request["repository"]), run_git=git, deadline=deadline,
                           checkout_identity=request["checkout_identity"])


def diagnostic_error(error):
    """오류 문자열에는 명령 인자나 외부 응답이 들어갈 수 있다."""
    if error is None:
        return None
    value = {"type": type(error).__name__}
    if isinstance(error, OSError) and type(error.errno) is int:
        value["errno"] = error.errno
    if isinstance(error, StopRequested):
        value["state"] = error.state
    return value


@contextlib.contextmanager
def auxiliary_execution(request, deadline):
    """접수 및 조회에도 동일한 자손 정리 경계를 사용한다."""
    if time.monotonic() >= deadline:
        raise TimeoutError("조회 실행 예산이 소진되었습니다.")
    if sys.platform == "darwin" and not process_identity(os.getpid(), deadline=deadline):
        raise RuntimeError("macOS 프로세스 조회(ps)가 제한되어 조회 명령의 Supervisor 소유 경계를 "
                           "확인할 수 없습니다. 프로세스 조회가 허용된 환경에서 같은 Job ID로 status 또는 "
                           "wait를 실행하세요.")
    if sys.platform.startswith("linux") and len(list(Path("/proc/self/task").iterdir())) != 1:
        raise RuntimeError("Linux 보조 조회는 단일 태스크 소유 경계에서 실행해야 합니다.")
    directory = Path(tempfile.mkdtemp(prefix="primal-watch-query-")).resolve()
    windows_job = None
    execution = None
    restore_subreaper = False
    failure = None
    try:
        if sys.platform.startswith("linux") and subreaper_setting() is False:
            enable_subreaper()
            restore_subreaper = True
        elif os.name == "nt":
            windows_job = WindowsJob(assign_self=False)
        execution = Execution(directory, {**request, "job_id": uuid.uuid4().hex, "timeout": 30},
                              windows_job, honour_cancel=False, gate_windows=windows_job is not None,
                              diagnose_cleanup=True)
        execution.deadline = deadline
        yield execution
    except BaseException as error:
        failure = error.__context__ or error
        raise
    finally:
        try:
            try:
                if execution is not None and not execution.cleanup(failure):
                    raise RuntimeError("소유 자원 정리를 확인하지 못했습니다.")
            finally:
                if windows_job:
                    windows_job.close()
                if restore_subreaper:
                    subreaper_setting(False)
            shutil.rmtree(directory)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            if execution is not None and execution.cleanup_diagnostic is not None:
                try:
                    atomic_json(directory / "cleanup.json", execution.cleanup_diagnostic)
                except OSError:
                    # 파일 기록 실패와 무관하게 조회는 비성공이며 경로를 안내한다.
                    pass
            original = f" 원래 오류 유형: {type(failure).__name__}." if failure is not None else ""
            raise RuntimeError(f"조회 자원 정리 미확인 ({type(error).__name__}).{original} "
                               f"실행 경계 기록: {directory}") from error


def result_target(request):
    if request["kind"] == "ci":
        return request["ci_target"]
    return {name: request[name] for name in ("repository", "python", "command", "labels", "parallel", "reverse")}


def notify(directory, request, result, *, execution=None):
    path = directory / "notification.json"
    notification = {"status": "FAILED", "attempted": True, "session_resumed": "UNVERIFIED"}
    if not request.get("thread"):
        return True
    try:
        return read_json(path)["cleanup_verified"] is True
    except FileNotFoundError:
        pass
    executable = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not executable or execution is None:
        atomic_json(path, {**notification, "status": "UNSUPPORTED", "cleanup_verified": True})
        return True
    guard = Execution(directory, {**request, "timeout": 15}, execution.windows_job, honour_cancel=False)
    final = notification
    try:
        guard.deadline = time.monotonic() + 5
        help_code, stdout, _ = guard.run([executable, "queue", "--help"], capture=True)
        help_text = stdout.decode(errors="replace")
        if help_code or "--thread" not in help_text or "--message" not in help_text:
            final = {**notification, "status": "UNSUPPORTED"}
        else:
            # 외부 로그와 인증 정보를 알림에 포함하지 않는다.
            message = (f"Codex watch: job={request['job_id']} status={result['status']} "
                       f"exit_code={result.get('exit_code')} elapsed={result['elapsed_seconds']:.3f}s "
                       f"result={directory / 'result.json'}")
            guard.deadline = time.monotonic() + 10
            code, _, _ = guard.run([executable, "queue", "--thread", request["thread"], "--message", message], capture=True)
            final = {**notification, "status": "ACCEPTED_UNCONFIRMED" if code == 0 else "FAILED", "queue_exit_code": code}
    except (OSError, RuntimeError, StopRequested, subprocess.SubprocessError):
        final = notification
    finally:
        try:
            verified = guard.cleanup()
        except (OSError, RuntimeError, subprocess.SubprocessError):
            verified = False
        if not verified:
            final = {**final, "status": "FAILED", "reason": "알림 소유 자손 정리 미확인"}
        atomic_json(path, {**final, "cleanup_verified": verified})
    return verified


def write_result(directory, request, result, started):
    result = {**result, "job_id": request["job_id"], "nonce": request["nonce"],
              "kind": request["kind"], "elapsed_seconds": round(time.monotonic() - started, 3),
              "finished_at": time.time(), "baseline": request.get("baseline"),
              "target": result_target(request)}
    # 이미 존재하는 결과를 교체하지 않는다.
    staging = directory / (".result-" + uuid.uuid4().hex)
    try:
        atomic_json(staging, result)
        os.link(staging, directory / "result.json")
    finally:
        staging.unlink(missing_ok=True)
    return result


def verify_execution_checkout(request):
    checkout = Path(request["repository"])
    try:
        identity = store.checkout_identity(checkout)
    except FileNotFoundError as error:
        raise ci.TargetChanged("원래 Execution checkout 또는 Git 관리 경로가 없습니다.") from error
    if identity != request["checkout_identity"]:
        raise ci.TargetChanged("Execution checkout 정체성이 변경되었습니다.")


def run_worker(root, job_id):
    directory = job_directory(root, job_id)
    request = read_json(directory / "request.json")
    validate_saved_request(request)
    if request["job_id"] != job_id or request["repository"] != str(root) or request["python"] != sys.executable:
        raise ValueError("Worker 요청 식별 정보 불일치")
    if not store.owns_reservation(directory, request):
        raise ValueError("Worker 활성 예약 소유권 불일치")
    with store.worker_lease(directory, request):
        if (not store.owns_reservation(directory, request)
                or (directory / "result.json").exists() or (directory / "state.json").exists()):
            raise ValueError("Worker가 실행 책임을 인수할 수 없습니다.")
        execute_job(directory, request)


def execute_job(directory, request):
    started = time.monotonic()
    execution = None
    ready = False
    test_exit_code = None
    launched_test = False
    errors = (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError)
    try:
        verify_execution_checkout(request)
        job = WindowsJob() if os.name == "nt" else None
        if os.name != "nt":
            enable_subreaper()
        if sys.platform == "darwin" and not process_identity(os.getpid(), deadline=request["ready_deadline"]):
            raise RuntimeError("Supervisor에 필요한 Worker 소유권 확인 불가")
        execution = Execution(directory, request, job)
        if (directory / "cancel").exists():
            raise StopRequested("CANCELLED")
        accepted = time.monotonic()
        if accepted >= request["ready_deadline"]:
            raise StopRequested("TIMED_OUT")
        execution.deadline = accepted + request["timeout"]
        atomic_json(directory / "state.json", {"ready": True, "job_id": request["job_id"],
                                               "nonce": request["nonce"]})
        ready = True
        execution.check()
        if request["kind"] == "local":
            before = snapshot(execution)
            if before != request["baseline"]:
                result = {"status": "STALE", "exit_code": None, "test_status": "NOT_STARTED"}
            else:
                command = [request["python"], str(Path(request["repository"]) / "scripts" / "dev.py"),
                           request["command"], *request["labels"]]
                if request["parallel"] is not None:
                    command += ["--parallel", str(request["parallel"])]
                if request["reverse"]:
                    command.append("--reverse")
                execution.last_exit_code = None
                launched_test = True
                code, _, _ = execution.run(command)
                test_exit_code = code
                try:
                    after = snapshot(execution)
                finally:
                    execution.last_exit_code = code
                actual = "PASSED" if code == 0 else "FAILED"
                result = {"status": actual if after == before else "STALE", "test_status": actual,
                          "exit_code": code, "final_baseline": after}
        else:
            result = ci.poll(lambda args, timeout: call_bounded(execution, args, timeout),
                             execution.check_cancel, execution.deadline, request["ci_target"])
    except ci.TargetChanged as error:
        result = {"status": "STALE", "exit_code": None, "error": str(error)}
    except StopRequested as error:
        result = {"status": error.state, "exit_code": execution.last_exit_code if launched_test else None}
        if request["kind"] == "ci":
            result.update(scope="specified_run_only", reason="로컬 감시 실행 중단")
    except errors as error:
        result = {"status": "ERROR", "exit_code": None, "error": str(error)}
        if execution and request["kind"] == "local":
            if launched_test and test_exit_code is None:
                test_exit_code = execution.last_exit_code
            result["exit_code"] = test_exit_code
            result["test_status"] = ("NOT_STARTED" if test_exit_code is None else
                                     "PASSED" if test_exit_code == 0 else "FAILED")
    try:
        verified = execution is None or execution.cleanup()
    except errors:
        verified = False
    if not verified:
        result = {**result, "status": "ERROR", "error": "검사 소유 자원 정리 미확인"}
    if not store.owns_reservation(directory, request):
        raise ValueError("최종 결과를 기록할 활성 예약 소유권이 없습니다.")
    result = write_result(directory, request, {**result, "ready": ready, "cleanup_verified": verified}, started)
    notified = notify(directory, request, result, execution=execution if verified else None)
    if verified and notified:
        store.release_reservation(directory, request)


if __name__ == "__main__":
    if os.name == "nt" and len(sys.argv) > 2 and sys.argv[1] == "--windows-query":
        if sys.stdin.buffer.read(1) != b"1":
            raise SystemExit(1)
        raise SystemExit(subprocess.call(sys.argv[2:], stdin=subprocess.DEVNULL, close_fds=True))
    if len(sys.argv) == 3 and sys.argv[1] == "--supervisor":
        run_supervisor(sys.argv[2])
        raise SystemExit(0)
    if len(sys.argv) != 3:
        raise SystemExit("Worker는 codex_wait.py에서 시작합니다.")
    run_worker(Path(sys.argv[1]), sys.argv[2])
