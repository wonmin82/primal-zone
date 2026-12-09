"""검사 Job의 공용 위치, 파일 소유권, 예약 및 Worker Lease를 관리한다."""

import contextlib
import ctypes
import errno
import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

SCHEMA_VERSION = 1
JOB_PATTERN = re.compile(r"[0-9a-f]{32}")
KEY_PATTERN = re.compile(r"[0-9a-f]{64}")


def _identity(info):
    if not info.st_ino:
        raise ValueError("파일 시스템의 파일 정체성을 확인할 수 없습니다.")
    return [info.st_dev, info.st_ino, getattr(info, "st_birthtime", None)]


def _safe_type(info, predicate):
    return predicate(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400


def _check(info, predicate, *, owned=False):
    if not _safe_type(info, predicate):
        raise ValueError("링크, Reparse Point 또는 예상과 다른 파일 유형입니다.")
    if owned and os.name != "nt" and info.st_uid != os.geteuid():
        raise ValueError("현재 사용자가 소유하지 않은 감시기 파일입니다.")
    return info


def _checked_stat(path, predicate, *, owned=False, dir_fd=None):
    return _check(os.stat(path, follow_symlinks=False, dir_fd=dir_fd), predicate, owned=owned)


if os.name == "nt":
    import msvcrt
    from ctypes import wintypes as w

    class _Overlapped(ctypes.Structure):
        _fields_ = [("internal", ctypes.c_size_t), ("internal_high", ctypes.c_size_t),
                    ("offset", w.DWORD), ("offset_high", w.DWORD), ("event", w.HANDLE)]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for _name, _arguments, _result in (
        ("CreateFileW", [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE], w.HANDLE),
        ("CloseHandle", [w.HANDLE], w.BOOL),
        ("GetFileType", [w.HANDLE], w.DWORD),
        ("GetCurrentProcess", [], w.HANDLE),
        ("LocalFree", [w.HANDLE], w.HANDLE),
        ("LockFileEx", [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.POINTER(_Overlapped)], w.BOOL),
        ("UnlockFileEx", [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, ctypes.POINTER(_Overlapped)], w.BOOL),
    ):
        getattr(_kernel, _name).argtypes = _arguments
        getattr(_kernel, _name).restype = _result

    _advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    for _name, _arguments, _result in (
        ("OpenProcessToken", [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)], w.BOOL),
        ("GetTokenInformation", [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)], w.BOOL),
        ("GetSecurityInfo", [w.HANDLE, ctypes.c_int, w.DWORD, ctypes.POINTER(w.LPVOID),
                             w.LPVOID, w.LPVOID, w.LPVOID, ctypes.POINTER(w.LPVOID)], w.DWORD),
        ("EqualSid", [w.LPVOID, w.LPVOID], w.BOOL),
    ):
        getattr(_advapi, _name).argtypes = _arguments
        getattr(_advapi, _name).restype = _result

    def _check_windows_lease_owner(descriptor):
        handle = msvcrt.get_osfhandle(descriptor)
        owner, security = w.LPVOID(), w.LPVOID()
        result = _advapi.GetSecurityInfo(handle, 1, 1, ctypes.byref(owner), None, None, None,
                                         ctypes.byref(security))
        if result:
            raise ctypes.WinError(result)
        token = w.HANDLE()
        try:
            if not _advapi.OpenProcessToken(_kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
                raise ctypes.WinError(ctypes.get_last_error())
            # TokenOwner는 해당 토큰으로 새 파일을 만들 때 사용하는 소유 SID다.
            for kind in (4, 1):
                size = w.DWORD()
                _advapi.GetTokenInformation(token, kind, None, 0, ctypes.byref(size))
                if ctypes.get_last_error() != 122 or not size.value:
                    raise ctypes.WinError(ctypes.get_last_error())
                buffer = ctypes.create_string_buffer(size.value)
                if not _advapi.GetTokenInformation(token, kind, buffer, size.value, ctypes.byref(size)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if _advapi.EqualSid(owner, w.LPVOID.from_buffer(buffer)):
                    return
            raise ValueError("현재 Windows 토큰이 소유하지 않은 Lease 파일입니다.")
        finally:
            if token:
                _kernel.CloseHandle(token)
            _kernel.LocalFree(security)

    def _windows_open(path, *, directory=False, protect_delete=False):
        # OPEN_REPARSE_POINT, OPEN_EXISTING, 비상속 SECURITY_ATTRIBUTES.
        # 조상 디렉터리는 FILE_SHARE_DELETE를 빼고 열어 검사 도중 경로 이동을 막는다.
        flags = 0x200000 | (0x02000000 if directory else 0)
        access = 0x80 if directory else 0x80000000  # FILE_READ_ATTRIBUTES / GENERIC_READ
        share = 3 if directory or protect_delete else 7
        handle = _kernel.CreateFileW(str(path), access, share,
                                     None, 3, flags, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        if _kernel.GetFileType(handle) != 1:
            _kernel.CloseHandle(handle)
            raise ValueError("일반 디스크 파일 핸들이 아닙니다.")
        try:
            return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT)
        except BaseException:
            _kernel.CloseHandle(handle)
            raise


@contextlib.contextmanager
def _open_directory(path):
    """검사한 조상만 통과하며 심볼릭 링크 또는 Junction 아래를 열지 않는다."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("정규화된 절대 디렉터리 경로가 필요합니다.")
    with contextlib.ExitStack() as stack:
        descriptor = None
        for directory in (*reversed(path.parents), path):
            if os.name == "nt":
                before = _checked_stat(directory, stat.S_ISDIR)
                descriptor = _windows_open(directory, directory=True)
            else:
                name = directory.name if descriptor is not None else str(directory)
                before = _checked_stat(name, stat.S_ISDIR, dir_fd=descriptor)
                descriptor = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            stack.callback(os.close, descriptor)
            opened = _check(os.fstat(descriptor), stat.S_ISDIR)
            if _identity(opened) != _identity(before):
                raise ValueError("감시기 디렉터리가 교체되었습니다.")
        yield descriptor


@contextlib.contextmanager
def _open_regular(path, *, owned=True, single_link=False, expected=None):
    """내용을 읽기 전에 실제 열린 파일의 유형과 정체성을 점검한다."""
    path = Path(path)
    with _open_directory(path.parent) as parent:
        name, parent = (path, None) if os.name == "nt" else (path.name, parent)
        before = _checked_stat(name, stat.S_ISREG, owned=owned, dir_fd=parent)
        if expected is not None and _identity(before) != expected:
            raise ValueError("예상한 감시기 파일 정체성과 일치하지 않습니다.")
        if os.name == "nt":
            descriptor = _windows_open(path, protect_delete=expected is not None)
        else:
            descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            os.set_inheritable(descriptor, False)
            if os.name == "nt" and expected is not None:
                _check_windows_lease_owner(descriptor)
            opened = _check(os.fstat(descriptor), stat.S_ISREG, owned=owned)
            if (_identity(before) != _identity(opened)
                    or (single_link and opened.st_nlink != 1)
                    or _identity(_checked_stat(name, stat.S_ISREG, owned=owned, dir_fd=parent)) != _identity(opened)):
                raise ValueError("감시기 파일이 교체되었거나 다른 경로와 연결되어 있습니다.")
            yield descriptor
        finally:
            os.close(descriptor)


def _read(path, *, single_link=False):
    with _open_regular(path, single_link=single_link) as descriptor:
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            return stream.read()


def read_json(path):
    path = Path(path)
    linked = path.name in {"request.json", "result.json"} or (path.parent.name == "active" and KEY_PATTERN.fullmatch(path.stem))
    value = json.loads(_read(path, single_link=not linked))
    if not isinstance(value, dict):
        raise ValueError("JSON object가 필요합니다.")
    return value


def _directory_id(path, *, owned=True):
    with _open_directory(path) as descriptor:
        return _identity(_check(os.fstat(descriptor), stat.S_ISDIR, owned=owned))


def _checkout_path(path):
    """Darwin의 경로 별칭은 실제 열린 디렉터리의 이름으로 정규화한다."""
    with _open_directory(path) as descriptor:
        identity = _identity(_check(os.fstat(descriptor), stat.S_ISDIR, owned=True))
        if sys.platform == "darwin":
            import fcntl

            name = fcntl.fcntl(descriptor, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]
            path = Path(os.fsdecode(name))
            if not path.is_absolute() or _identity(_checked_stat(path, stat.S_ISDIR, owned=True)) != identity:
                raise ValueError("열린 Checkout 경로의 정체성을 확인할 수 없습니다.")
        return path, identity


def _mkdir(path):
    with _open_directory(path.parent) as parent:
        try:
            if os.name == "nt":
                path.mkdir(mode=0o700)
            else:
                os.mkdir(path.name, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        _directory_id(path)


def _create_file(path):
    with _open_directory(path.parent) as parent:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if os.name == "nt":
            return os.open(path, flags, 0o600)
        return os.open(path.name, flags, 0o600, dir_fd=parent)


def _git_path(file, prefix=b""):
    data = _read(file, single_link=True)
    if not data.startswith(prefix) or not (value := os.fsdecode(data[len(prefix):].removesuffix(b"\n").removesuffix(b"\r"))):
        raise ValueError("Git worktree 경로 기록이 잘못되었습니다.")
    if "\0" in value or "\n" in value or "\r" in value:
        raise ValueError("Git 경로 기록에 지원하지 않는 문자가 있습니다.")
    return Path(os.path.abspath(file.parent / value))


def checkout_identity(root):
    """Git 명령을 실행하지 않고 표준 Primary/Linked worktree 관계를 확인한다."""
    checkout = Path(root).resolve(strict=True)
    for checkout in (checkout, *checkout.parents):
        git_file = checkout / ".git"
        try:
            info = git_file.lstat()
        except FileNotFoundError:
            continue
        break
    else:
        raise ValueError("Git 작업 Checkout을 찾을 수 없습니다.")
    checkout, checkout_id = _checkout_path(checkout)
    git_file = checkout / ".git"
    if _safe_type(info, stat.S_ISDIR):
        common = git_dir = git_file
        common_id = git_dir_id = _directory_id(git_dir)
    else:
        git_dir, git_dir_id = _checkout_path(_git_path(git_file, b"gitdir: "))
        common, common_id = _checkout_path(_git_path(git_dir / "commondir"))
        backlink = _git_path(git_dir / "gitdir")
        if (git_dir.parent != common / "worktrees" or backlink.name != ".git"
                or _checkout_path(backlink.parent) != (checkout, checkout_id)):
            raise ValueError("Linked worktree와 Git 관리 경로가 서로 일치하지 않습니다.")
    if common.name != ".git":
        raise ValueError("Primary checkout이 소유하는 표준 Git 디렉터리가 필요합니다.")
    # .git이라는 이름만 가진 디렉터리와 bare 또는 별도 Git 디렉터리를 거절한다.
    _checked_stat(common / "HEAD", stat.S_ISREG, owned=True)
    _directory_id(common / "objects")
    _directory_id(common / "refs")
    with _open_regular(common / "config", single_link=True) as descriptor:
        with os.fdopen(descriptor, "rb", closefd=False) as config:
            core = False
            for line in config:
                line = line.strip().lower()
                if line.startswith(b"["):
                    core = re.fullmatch(rb"\[\s*core\s*\](?:\s*[;#].*)?", line) is not None
                if core and re.match(rb"(?:bare|worktree)(?:\s*=|\s|$)", line):
                    key, _, value = line.partition(b"=")
                    if key.strip() == b"worktree" or not re.fullmatch(rb"(?:false|no|off|0)(?:\s*[;#].*)?", value.strip()):
                        raise ValueError("bare 또는 별도 Git 작업 위치는 지원하지 않습니다.")
    return {"checkout": str(checkout), "checkout_id": checkout_id,
            "git_dir": str(git_dir), "git_dir_id": git_dir_id,
            "common_dir": str(common), "common_id": common_id, "primary": str(common.parent)}


def _store(identity, *, create):
    path = Path(identity["primary"])
    for name in ("work", "codex-watch"):
        path = path / name
        if create:
            _mkdir(path)
        else:
            try:
                _directory_id(path)
            except FileNotFoundError:
                pass
    return path


def work_root(root, *, create=True):
    return _store(checkout_identity(root), create=create)


def job_directory(root, job_id, *, create=True):
    if not isinstance(job_id, str) or not JOB_PATTERN.fullmatch(job_id):
        raise ValueError("잘못된 Job ID입니다.")
    directory = work_root(root, create=create) / job_id
    try:
        _directory_id(directory)
    except FileNotFoundError:
        pass
    return directory


def check_legacy(root):
    """버전 전환 전 모든 등록 Worktree에서 기존 예약이 없는지 확인한다."""
    identity = checkout_identity(root)
    primary = Path(identity["primary"])
    checkouts = [primary]
    worktrees = Path(identity["common_dir"]) / "worktrees"
    try:
        _directory_id(worktrees)
    except FileNotFoundError:
        pass
    else:
        for entry in worktrees.iterdir():
            _directory_id(entry)
            git_file = _git_path(entry / "gitdir")
            if git_file.name != ".git" or _git_path(git_file, b"gitdir: ") != entry:
                raise ValueError("등록된 Worktree의 구버전 예약을 확인할 수 없습니다.")
            checkouts.append(git_file.parent)
    for checkout in checkouts:
        directory = checkout / "work" / "codex-watch"
        try:
            _directory_id(directory)
        except FileNotFoundError:
            continue
        for path in directory.iterdir():
            if path.name.startswith(".active-") and path.suffix == ".json":
                raise ValueError(f"구버전 활성 등록이 남아 있습니다: {path}. 실행 및 자원 정리를 확인하세요.")


def reservation_key(request):
    if request["kind"] == "local":
        identity = request["checkout_identity"]
        ids = [identity.get(name) for name in ("common_id", "checkout_id", "git_dir_id")]
        if any(not isinstance(value, list) or len(value) != 3 or type(value[0]) is not int
               or type(value[1]) is not int or not value[1]
               or (value[2] is not None and type(value[2]) not in {int, float}) for value in ids):
            raise ValueError("로컬 예약에 필요한 Checkout 파일 정체성이 잘못되었습니다.")
        key = ["local", *ids]
    elif request["kind"] == "ci":
        target = request["ci_target"]
        key = ["ci", target["repo"].lower(), target["run_id"], target["attempt"]]
    else:
        raise ValueError("지원하지 않는 예약 종류입니다.")
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def validate_reservation_key(request):
    key = request.get("reservation_key")
    if isinstance(key, str) and KEY_PATTERN.fullmatch(key):
        if key == reservation_key(request):
            return
        if request["kind"] == "local":
            # 과거 불변 기록의 읽기 및 원래 링크 확인에만 사용한다.
            old_target = ["local", os.path.normcase(request["repository"])]
            if key == hashlib.sha256(json.dumps(old_target).encode()).hexdigest():
                return
    raise ValueError("저장된 활성 예약 키가 잘못되었습니다.")


def validate_request_location(root, directory, request):
    identity = checkout_identity(root)
    saved = request.get("checkout_identity")
    if type(request.get("schema_version")) is not int or request["schema_version"] != SCHEMA_VERSION:
        raise ValueError("지원하지 않는 Job 저장 형식입니다.")
    if not isinstance(saved, dict) or saved.keys() != identity.keys():
        raise ValueError("저장 요청의 Checkout 정체성이 잘못되었습니다.")
    if saved["common_id"] != identity["common_id"]:
        raise ValueError("요청의 공용 저장소 정체성이 일치하지 않습니다.")
    for name in ("common_dir", "primary"):
        if (saved[name] != identity[name]
                and _checkout_path(Path(saved[name])) != _checkout_path(Path(identity[name]))):
            raise ValueError("요청의 공용 저장소 정체성이 일치하지 않습니다.")
    checkout = request.get("repository")
    if (not isinstance(checkout, str) or not Path(checkout).is_absolute()
            or ".." in Path(checkout).parts or checkout != saved["checkout"]
            or not isinstance(saved["git_dir"], str) or not Path(saved["git_dir"]).is_absolute()):
        raise ValueError("요청의 원래 실행 Checkout이 잘못되었습니다.")
    if any(not isinstance(saved[name], list) or len(saved[name]) != 3 for name in ("checkout_id", "git_dir_id")):
        raise ValueError("요청의 실행 경로 정체성이 잘못되었습니다.")
    common = Path(saved["common_dir"])
    git_dir = Path(saved["git_dir"])
    if not ((git_dir == common and checkout == saved["primary"]) or
            (git_dir.parent == common / "worktrees" and checkout != saved["primary"])):
        raise ValueError("요청의 Checkout과 Git 관리 경로 관계가 잘못되었습니다.")
    job_id = request.get("job_id")
    if not isinstance(job_id, str) or not JOB_PATTERN.fullmatch(job_id) or directory != _store(identity, create=False) / job_id:
        raise ValueError("Job 디렉터리가 공용 저장 범위를 벗어났습니다.")
    validate_reservation_key(request)


def prepare_job(directory, request):
    """고유 Job 디렉터리에 빈 잠금 파일과 불변 요청을 준비한다."""
    _directory_id(directory)
    descriptor = _create_file(directory / "worker.lock")
    try:
        info = _check(os.fstat(descriptor), stat.S_ISREG, owned=True)
        request.update(schema_version=SCHEMA_VERSION, lease_id=_identity(info))
    finally:
        os.close(descriptor)
    descriptor = _create_file(directory / "request.json")
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(request, stream, ensure_ascii=False, sort_keys=True)
        stream.flush()
        if os.name != "nt":
            os.fchmod(stream.fileno(), 0o400)
        os.fsync(stream.fileno())
    return request


def _reservation_path(directory, request, *, create=False):
    validate_reservation_key(request)
    active = directory.parent / "active"
    if create:
        _mkdir(active)
    else:
        _directory_id(active)
    return active / (request["reservation_key"] + ".json")


def reservation_status(directory, request):
    source = _checked_stat(directory / "request.json", stat.S_ISREG, owned=True)
    try:
        active = _reservation_path(directory, request)
        claimed = _checked_stat(active, stat.S_ISREG, owned=True)
    except FileNotFoundError:
        if source.st_nlink != 1:
            # 동시 예약 해제 중일 수 있으므로 요청 링크 수를 다시 읽는다.
            if _checked_stat(directory / "request.json", stat.S_ISREG, owned=True).st_nlink != 1:
                raise ValueError("예약과 요청의 파일 정체성을 확인할 수 없습니다.")
        return "RELEASED"
    if _identity(source) == _identity(claimed):
        if claimed.st_nlink != 2:
            raise ValueError("활성 예약과 요청의 Hard link 수가 잘못되었습니다.")
        return "HELD"
    if source.st_nlink != 1:
        current = _checked_stat(directory / "request.json", stat.S_ISREG, owned=True)
        if _identity(current) != _identity(source) or current.st_nlink != 1:
            raise ValueError("활성 예약과 요청의 파일 정체성이 일치하지 않습니다.")
    return "RELEASED"


def owns_reservation(directory, request):
    return reservation_status(directory, request) == "HELD"


def _active_request(path, directory):
    existing = read_json(path)
    job_id = existing.get("job_id")
    if not isinstance(job_id, str) or not JOB_PATTERN.fullmatch(job_id) or job_id == directory.name:
        raise ValueError("기존 예약의 Job 또는 예약 생성 결과를 확인할 수 없습니다.")
    existing_directory = directory.parent / job_id
    _directory_id(existing_directory)
    if (existing.get("reservation_key") != path.stem
            or existing.get("schema_version") != SCHEMA_VERSION
            or read_json(existing_directory / "request.json") != existing):
        raise ValueError("기존 예약과 불변 요청 소유권이 불일치합니다.")
    if not owns_reservation(existing_directory, existing):
        _checked_stat(path, stat.S_ISREG, owned=True)
        raise ValueError("기존 예약과 불변 요청 소유권이 불일치합니다.")
    return existing


def _conflicting_local_request(target, directory, request):
    """물리 키가 다른 예약도 재사용된 실행 경로에서는 겹칠 수 있다."""
    current = Path(request["repository"])
    for path in target.parent.iterdir():
        if path == target:
            continue
        if path.suffix != ".json" or not KEY_PATTERN.fullmatch(path.stem):
            raise ValueError("공용 활성 예약의 파일 이름을 확인할 수 없습니다.")
        try:
            existing = _active_request(path, directory)
        except FileNotFoundError:
            if not path.exists():
                continue  # 다른 Worker가 자기 예약을 정상 해제했다.
            raise
        if existing["kind"] != "local":
            continue
        original = Path(existing["repository"])
        if (existing["checkout_identity"]["checkout_id"] == request["checkout_identity"]["checkout_id"]
                or original == current):
            return existing
        try:
            if original.samefile(current):
                return existing  # 이전 버전이 저장한 대소문자 또는 경로 별칭
        except FileNotFoundError:
            if not current.is_dir():
                raise
    return None


def reserve(directory, request):
    """유일하게 link에 성공한 호출자만 Worker를 생성할 수 있다."""
    source = directory / "request.json"
    original = _checked_stat(source, stat.S_ISREG, owned=True)
    if original.st_nlink != 1 or read_json(source) != request:
        raise ValueError("새 요청 파일이 원래 요청과 일치하지 않거나 이미 예약되었습니다.")
    if request.get("reservation_key") != reservation_key(request):
        raise ValueError("새 Job에는 현재 예약 키가 필요합니다.")
    target = _reservation_path(directory, request, create=True)
    with _open_directory(directory) as source_dir, _open_directory(target.parent) as target_dir:
        try:
            if os.name == "nt":
                os.link(source, target)
            else:
                os.link(source.name, target.name, src_dir_fd=source_dir, dst_dir_fd=target_dir, follow_symlinks=False)
        except FileExistsError:
            return _active_request(target, directory)
        if (_identity(_checked_stat(source, stat.S_ISREG, owned=True)) != _identity(original)
                or not owns_reservation(directory, request)):
            raise ValueError("새 예약을 확정할 수 없습니다. 요청을 보존합니다.")
        if request["kind"] != "local":
            return None
        try:
            conflict = _conflicting_local_request(target, directory, request)
        except (OSError, TypeError, ValueError, KeyError) as error:
            raise ValueError(f"기존 로컬 예약을 확인할 수 없습니다. 새 Worker 없이 예약을 보존합니다: {target}") from error
        if conflict is not None:
            # 링크를 공개한 뒤 검사해야 서로 다른 키를 사용한 두 요청도 함께 시작하지 못한다.
            # 관측된 충돌에서만 새 Launcher 자신의 링크를 해제한다. 아직 Worker는 없다.
            release_reservation(directory, request)
            return conflict
    return None


def release_reservation(directory, request):
    target = _reservation_path(directory, request)
    with _open_directory(target.parent) as descriptor:
        if not owns_reservation(directory, request) or read_json(directory / "request.json") != request:
            raise ValueError("소유권이 확인된 예약만 해제할 수 있습니다.")
        # 정상 구현에서는 생성자/Worker만 해당 예약을 해제할 수 있다. 수동 복구
        # 전에 관련 Launcher/Worker의 종료를 확인해야 이 검사와 경쟁하지 않는다.
        if os.name == "nt":
            target.unlink()
        else:
            os.unlink(target.name, dir_fd=descriptor)


@contextlib.contextmanager
def _lock(descriptor, *, exclusive):
    """잠금 충돌만 False로 반환한다. 그 밖의 오류는 상위 호출자가 판정한다."""
    if os.name == "nt":
        handle = msvcrt.get_osfhandle(descriptor)
        overlapped = _Overlapped()
        flags = 1 | (2 if exclusive else 0)
        if not _kernel.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(overlapped)):
            code = ctypes.get_last_error()
            if code != 33:  # ERROR_LOCK_VIOLATION
                raise ctypes.WinError(code)
            yield False
            return
        try:
            yield True
        finally:
            if not _kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped)):
                raise ctypes.WinError(ctypes.get_last_error())
    else:
        import fcntl

        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        try:
            fcntl.flock(descriptor, mode | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in {errno.EAGAIN, errno.EWOULDBLOCK}:
                raise
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(descriptor, fcntl.LOCK_UN)


def _verify_lease(path, request):
    expected = request.get("lease_id")
    if not isinstance(expected, list) or len(expected) != 3:
        raise ValueError("요청의 Lease 정체성이 잘못되었습니다.")
    try:
        info = _checked_stat(path, stat.S_ISREG, owned=True)
    except FileNotFoundError as error:
        raise ValueError("요청에 연결된 Lease 파일이 없습니다.") from error
    if _identity(info) != expected or info.st_nlink != 1:
        raise ValueError("요청의 원래 Lease 파일이 교체되었습니다.")
    return expected


def observe_lease(directory, request):
    path = directory / "worker.lock"
    try:
        expected = _verify_lease(path, request)
        with _open_regular(path, single_link=True, expected=expected) as descriptor:
            with _lock(descriptor, exclusive=False) as acquired:
                _verify_lease(path, request)
                return "AVAILABLE" if acquired else "HELD"
    except FileNotFoundError as error:
        raise ValueError("관측 도중 원래 Lease 경로가 사라졌습니다.") from error
    except OSError:
        return "UNKNOWN"


@contextlib.contextmanager
def worker_lease(directory, request):
    """준비 제한 내 예약 소유자가 배타 Lease를 얻고 정리가 끝날 때까지 유지한다."""
    if not owns_reservation(directory, request):
        raise ValueError("실행 요청의 활성 예약을 소유하지 않습니다.")
    path = directory / "worker.lock"
    expected = _verify_lease(path, request)
    with _open_regular(path, single_link=True, expected=expected) as descriptor:
        while time.monotonic() < request["ready_deadline"]:
            with _lock(descriptor, exclusive=True) as acquired:
                if acquired:
                    _verify_lease(path, request)
                    if not owns_reservation(directory, request):
                        raise ValueError("Lease 획득 중 활성 예약 소유권을 잃었습니다.")
                    yield
                    return
            remaining = request["ready_deadline"] - time.monotonic()
            if remaining > 0:
                time.sleep(min(0.01, remaining))
    raise TimeoutError("준비 제한 안에 배타 Lease를 획득하지 못했습니다. 활성 예약을 보존합니다.")
