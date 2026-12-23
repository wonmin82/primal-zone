"""Linux 자식 후보 탐색. 신호 전송 권한은 호출자가 pidfd로 별도 확인한다."""

import os
from pathlib import Path
from time import monotonic


def verify_namespace():
    pid = str(os.getpid())
    if (os.readlink("/proc/self") != pid
            or next((line.split()[1:] for line in Path("/proc/self/status").read_bytes().splitlines()
                     if line.startswith(b"NSpid:")), []) != [pid.encode("ascii")]):
        raise RuntimeError("/proc PID 네임스페이스가 실행 프로세스와 일치하지 않습니다.")


def _check_time(deadline):
    if deadline is not None and monotonic() >= deadline:
        raise TimeoutError("Linux 자식 프로세스 조회 시간 초과")


def _scan_parents(parent, deadline):
    """CONFIG_PROC_CHILDREN이 없는 커널에서 프로세스별 PPid를 확인한다."""
    children = set()
    for entry in Path("/proc").iterdir():
        _check_time(deadline)
        if not entry.name.isdecimal():
            continue
        pid = int(entry.name)
        try:
            status = (entry / "status").read_bytes()
        except FileNotFoundError as error:
            # 열거 직후 종료됐을 때만 건너뛴다. 살아 있는 PID의 조회 실패는 전파한다.
            try:
                fd = os.pidfd_open(pid)
            except ProcessLookupError:
                continue
            os.close(fd)
            raise PermissionError("실행 중인 PID의 부모를 확인할 수 없습니다.") from error
        parents = [line[5:].strip() for line in status.splitlines() if line.startswith(b"PPid:")]
        if len(parents) != 1 or not parents[0].isdigit():
            raise ValueError("Linux PPid 정보 형식 오류")
        if int(parents[0]) == parent:
            children.add(pid)
    return children


def direct_children(pid, deadline):
    children = set()
    for task in Path(f"/proc/{pid}/task").iterdir():
        _check_time(deadline)
        try:
            children.update(int(child) for child in (task / "children").read_bytes().split())
        except FileNotFoundError:
            try:
                task.stat()
            except FileNotFoundError:
                continue
            # 현재 스레드에도 인터페이스가 없을 때만 전체 목록을 조회한다.
            try:
                Path("/proc/thread-self/children").stat()
            except FileNotFoundError:
                Path("/proc/thread-self").stat()
                return _scan_parents(pid, deadline)
            raise
    return children
