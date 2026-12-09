"""검사 기준에 필요한 소스만 링크를 따라가지 않고 읽는다."""

import contextlib
import ctypes
import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path, PurePosixPath

SOURCE_SUFFIXES = {".py", ".js", ".cjs", ".mjs", ".json", ".toml", ".yaml", ".yml",
                   ".md", ".csv", ".txt", ".html", ".css", ".ini", ".cfg", ".lock"}


def safe_source(name, *, untracked=False):
    path = PurePosixPath(name)
    parts = name.lower().replace("\\", "/").split("/")
    if any(part in {".git", ".venv", "node_modules", "work", "logs", ".static",
                    ".aws", ".ssh", "secrets", "credentials"} for part in parts):
        return False
    secret_modules = {"secret_settings.py", "secrets.py", "credentials.py", "credential.py", "passwords.py", "tokens.py"}
    if path.name.lower() in secret_modules or (path.suffix != ".py" and any(
            word in path.name.lower() for word in ("secret", "credential", "password", "token"))):
        return False
    if path.name.lower() in {"auth.json", "auth.yaml", "auth.yml", "auth.toml", "auth.ini"}:
        return False
    if path.name.startswith(".env") or path.suffix.lower() in {".db", ".db3", ".sqlite", ".sqlite3", ".log", ".pem", ".key", ".cert"}:
        return False
    if untracked and not (parts[0] in {"game", "scripts", "docs", ".github", ".codex"}
                          or path.name in {"AGENTS.md", "README.md", ".gitignore", "pyproject.toml",
                                           "uv.lock", "package.json", "package-lock.json"}):
        return False
    return path.suffix.lower() in SOURCE_SUFFIXES or path.name == ".gitignore"


def check_deadline(deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError("Fingerprint 시간 제한이 만료되었습니다.")


def hash_content(read, deadline):
    digest = hashlib.sha256()
    while True:
        check_deadline(deadline)
        chunk = read(128 * 1024)
        if not chunk:
            return digest.digest()
        digest.update(chunk)


def same(before, after):
    if before != after:
        raise ValueError("Fingerprint 산출 중 소스 또는 실행 Checkout이 변경되었습니다.")


def file_identity(info):
    return (info.st_dev, info.st_ino, getattr(info, "st_birthtime", None))


def posix_stamp(info):
    identity = (*file_identity(info), info.st_mode)
    if stat.S_ISDIR(info.st_mode):
        return identity
    return (*identity, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextlib.contextmanager
def posix_root(root):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    # Checkout 경로의 모든 조상도 FD를 기준으로 열어 중간 경로 교체를 추적하지 않는다.
    with contextlib.ExitStack() as cleanup:
        directory = os.open(root.anchor, flags)
        cleanup.callback(os.close, directory)
        for part in root.parts[1:]:
            directory = os.open(part, flags, dir_fd=directory)
            cleanup.callback(os.close, directory)
        yield directory


def posix_source(root_fd, parts, deadline, *, read_content):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    parent = root_fd
    observed = []
    with contextlib.ExitStack() as cleanup:
        for index, part in enumerate(parts):
            try:
                info = os.stat(part, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                return tuple(observed), b"MISSING", b""
            stamp = posix_stamp(info)
            observed.append(stamp)
            mode = info.st_mode
            if stat.S_ISLNK(mode):
                target = os.fsencode(os.readlink(part, dir_fd=parent))
                same(stamp, posix_stamp(os.stat(part, dir_fd=parent, follow_symlinks=False)))
                return tuple(observed), b"LINK", target
            if not stat.S_ISDIR(mode):
                break
            directory = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            cleanup.callback(os.close, directory)
            same(stamp, posix_stamp(os.fstat(directory)))
            parent = directory
        if not stat.S_ISREG(mode) or index != len(parts) - 1:
            return tuple(observed), f"TYPE:{stat.S_IFMT(mode)}".encode(), b""
        if info.st_nlink != 1:
            raise ValueError("여러 이름이 연결된 소스 파일의 내용은 읽지 않습니다.")
        tag = f"FILE:{mode & 0o111:o}".encode()
        if not read_content:
            return tuple(observed), tag, b""
        check_deadline(deadline)
        fd = os.open(part, flags, dir_fd=parent)
        cleanup.callback(os.close, fd)
        # FIFO로 바뀌더라도 open에서 대기하지 않고, 읽기 전에 유형 및 정체성을 검증한다.
        same(stamp, posix_stamp(os.fstat(fd)))
        content = hash_content(lambda size: os.read(fd, size), deadline)
        same(stamp, posix_stamp(os.fstat(fd)))
        same(stamp, posix_stamp(os.stat(part, dir_fd=parent, follow_symlinks=False)))
        return tuple(observed), tag, content


class WindowsSources:
    """로컬 드라이브부터 상대 HANDLE을 사용해 중간 reparse 경유를 막는다."""

    def __init__(self):
        from ctypes import wintypes as w

        class UnicodeString(ctypes.Structure):
            _fields_ = [("length", w.USHORT), ("capacity", w.USHORT), ("text", w.LPWSTR)]

        class ObjectAttributes(ctypes.Structure):
            _fields_ = [("length", w.ULONG), ("root", w.HANDLE),
                        ("name", ctypes.POINTER(UnicodeString)), ("attributes", w.ULONG),
                        ("security", ctypes.c_void_p), ("quality", ctypes.c_void_p)]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        ntdll = ctypes.WinDLL("ntdll")
        signatures = (
            (kernel, "CreateFileW", [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE], w.HANDLE),
            (kernel, "CloseHandle", [w.HANDLE], w.BOOL),
            (kernel, "GetFileType", [w.HANDLE], w.DWORD),
            (kernel, "DeviceIoControl", [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p,
                                         w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p], w.BOOL),
            (ntdll, "NtCreateFile", [ctypes.POINTER(w.HANDLE), w.ULONG, ctypes.POINTER(ObjectAttributes),
                                    ctypes.c_void_p, ctypes.c_void_p, w.ULONG, w.ULONG,
                                    w.ULONG, w.ULONG, ctypes.c_void_p, w.ULONG], w.LONG),
            (ntdll, "RtlNtStatusToDosError", [w.LONG], w.ULONG),
        )
        for library, name, args, result in signatures:
            function = getattr(library, name)
            function.argtypes = args
            function.restype = result
        self.kernel, self.ntdll = kernel, ntdll
        self.UnicodeString, self.ObjectAttributes = UnicodeString, ObjectAttributes

    def adopt(self, handle):
        import msvcrt

        try:
            if self.kernel.GetFileType(handle) != 1:  # FILE_TYPE_DISK
                raise ValueError("디스크 파일이 아닌 소스 HANDLE을 읽지 않습니다.")
            return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT)
        except BaseException:
            self.kernel.CloseHandle(handle)
            raise

    @contextlib.contextmanager
    def root(self, root):
        if not (len(root.drive) == 2 and root.drive[0].isascii() and root.drive[0].isalpha()
                and root.drive[1] == ":"):
            raise ValueError("Fingerprint에는 로컬 Windows 드라이브 경로가 필요합니다.")
        with contextlib.ExitStack() as cleanup:
            # FILE_READ_ATTRIBUTES, 공유 읽기/쓰기/삭제, OPEN_EXISTING,
            # FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT
            handle = self.kernel.CreateFileW("\\\\?\\" + root.anchor, 0x80, 7, None, 3, 0x02200000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            fd = self.adopt(handle)
            cleanup.callback(os.close, fd)
            for part in root.parts[1:]:
                if self.metadata(fd)[0] != b"DIRECTORY":
                    raise ValueError("실행 Checkout 경로의 링크를 따라가지 않습니다.")
                fd = self.open_relative(fd, part)
                cleanup.callback(os.close, fd)
            if self.metadata(fd)[0] != b"DIRECTORY":
                raise ValueError("실행 Checkout 디렉터리를 검증할 수 없습니다.")
            yield fd

    def open_relative(self, parent, part, *, read_content=False):
        import msvcrt
        from ctypes import wintypes as w

        if "\\" in part or ":" in part or "/" in part or part in {"", ".", ".."}:
            raise ValueError("Windows 소스 경로 구성요소가 잘못되었습니다.")
        length = len(part.encode("utf-16-le"))
        if length > 65532:
            raise ValueError("Windows 소스 경로 구성요소가 너무 깁니다.")
        name = self.UnicodeString(length, length + 2, part)
        # OBJ_CASE_INSENSITIVE. OBJ_INHERIT 없이 HANDLE을 만든다.
        attributes = self.ObjectAttributes(ctypes.sizeof(self.ObjectAttributes),
                                           msvcrt.get_osfhandle(parent), ctypes.pointer(name), 0x40)
        io_status = (ctypes.c_size_t * 2)()
        handle = w.HANDLE()
        # FILE_OPEN_REPARSE_POINT | FILE_SYNCHRONOUS_IO_NONALERT.
        # HANDLE 하나에서 경로 한 요소만 연다. 데이터용 HANDLE은 FILE_NON_DIRECTORY_FILE도 요구한다.
        options = 0x00200020 | (0x40 if read_content else 0)
        access = 0x00100080 | (1 if read_content else 0)  # SYNCHRONIZE | FILE_READ_ATTRIBUTES | FILE_READ_DATA
        result = self.ntdll.NtCreateFile(ctypes.byref(handle), access, ctypes.byref(attributes),
                                       io_status, None, 0, 7, 1, options, None, 0)
        if result < 0:
            error = self.ntdll.RtlNtStatusToDosError(result)
            if error in {2, 3}:
                raise FileNotFoundError(part)
            raise ctypes.WinError(error)
        return self.adopt(handle.value)

    def metadata(self, fd):
        info = os.fstat(fd)
        if not info.st_ino:
            raise ValueError("Windows 소스 HANDLE의 파일 정체성을 확인할 수 없습니다.")
        stamp = (*file_identity(info), info.st_file_attributes)
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            kind = b"REPARSE"
        elif stat.S_ISDIR(info.st_mode):
            return b"DIRECTORY", stamp
        elif stat.S_ISREG(info.st_mode):
            kind = b"FILE"
        else:
            raise ValueError("Windows 소스 HANDLE의 파일 유형을 확인할 수 없습니다.")
        return kind, (*stamp, info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_nlink)

    def reparse_data(self, fd):
        import msvcrt
        from ctypes import wintypes as w

        buffer = ctypes.create_string_buffer(16 * 1024)
        length = w.DWORD()
        # FSCTL_GET_REPARSE_POINT는 HANDLE에 연결된 링크 자료만 돌려준다.
        if not self.kernel.DeviceIoControl(msvcrt.get_osfhandle(fd), 0x000900A8, None, 0, buffer, len(buffer),
                                          ctypes.byref(length), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return buffer.raw[:length.value]

    def source(self, root, parts, deadline, *, read_content):
        parent = root
        observed = []
        with contextlib.ExitStack() as cleanup:
            for index, part in enumerate(parts):
                try:
                    fd = self.open_relative(parent, part)
                except FileNotFoundError:
                    return tuple(observed), b"MISSING", b""
                cleanup.callback(os.close, fd)
                kind, stamp = self.metadata(fd)
                observed.append(stamp)
                if kind == b"REPARSE":
                    data = self.reparse_data(fd)
                    same((kind, stamp), self.metadata(fd))
                    return tuple(observed), kind, data
                if kind == b"FILE":
                    break
                parent = fd
            if kind != b"FILE" or index != len(parts) - 1:
                return tuple(observed), b"TYPE:" + kind, b""
            if stamp[-1] != 1:
                raise ValueError("여러 이름이 연결된 소스 파일의 내용은 읽지 않습니다.")
            if not read_content:
                return tuple(observed), kind, b""
            check_deadline(deadline)
            reader = self.open_relative(parent, part, read_content=True)
            cleanup.callback(os.close, reader)
            same((kind, stamp), self.metadata(reader))
            data = hash_content(lambda size: os.read(reader, size), deadline)
            same((kind, stamp), self.metadata(reader))
            return tuple(observed), kind, data


def source_inventory(raw):
    selected = set()
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        if entry[1:2] != b" " or len(entry) <= 2:
            raise ValueError("Git 소스 목록 응답이 잘못되었습니다.")
        encoded = entry[2:]
        name = os.fsdecode(encoded)
        if safe_source(name, untracked=entry.startswith(b"? ")):
            parts = name.split("/")
            if any(part in {"", ".", ".."} for part in parts):
                raise ValueError("Git 소스 경로가 실행 범위를 벗어났습니다.")
            selected.add(encoded)
    return sorted(selected)


def snapshot(root, *, run_git, deadline, checkout_identity=None):
    """최대 10초의 부모 예산으로 HEAD와 안전하게 열린 소스의 SHA-256을 산출한다."""
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("정규화된 실행 Checkout 절대 경로가 필요합니다.")
    deadline = min(deadline, time.monotonic() + 10)

    def git(*args):
        check_deadline(deadline)
        completed = run_git(["git", "-C", str(root), *args], deadline)
        check_deadline(deadline)
        if completed.returncode != 0 or not isinstance(completed.stdout, bytes):
            raise ValueError("Fingerprint에 필요한 Git 정보를 확인할 수 없습니다.")
        return completed.stdout

    def manifest():
        refs = git("rev-parse", "HEAD", "--symbolic-full-name", "HEAD").splitlines()
        if len(refs) != 2 or not re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", refs[0]):
            raise ValueError("Fingerprint에 필요한 Git HEAD를 확인할 수 없습니다.")
        if refs[1] != b"HEAD" and not refs[1].startswith(b"refs/heads/"):
            raise ValueError("Fingerprint에 필요한 Git 브랜치를 확인할 수 없습니다.")
        branch = os.fsdecode(refs[1].removeprefix(b"refs/heads/")) if refs[1] != b"HEAD" else None
        files = source_inventory(git("ls-files", "-t", "--cached", "--others", "--exclude-standard", "-z"))
        return refs[0].decode("ascii"), branch, files

    check_deadline(deadline)
    windows = WindowsSources() if os.name == "nt" else None
    open_root = windows.root if windows else posix_root
    inspect = windows.source if windows else posix_source
    with open_root(root) as anchor:
        root_identity = file_identity(os.fstat(anchor))
        if checkout_identity is not None:
            same(checkout_identity["checkout"], str(root))
            same(tuple(checkout_identity["checkout_id"]), root_identity)
        head, branch, files = manifest()
        digest = hashlib.sha256()
        evidence = {}
        identity = checkout_identity if checkout_identity is not None else [str(root), *root_identity]
        digest.update(json.dumps([head, identity], ensure_ascii=True, sort_keys=True).encode("ascii"))
        for encoded in files:
            check_deadline(deadline)
            parts = os.fsdecode(encoded).split("/")
            observed, kind, content = inspect(anchor, parts, deadline, read_content=True)
            for value in (encoded, kind, content):
                digest.update(len(value).to_bytes(8, "big") + value)
            evidence[encoded] = (observed, kind, content if kind in {b"LINK", b"REPARSE"} else b"")
        same((head, branch, files), manifest())
        for encoded in files:
            check_deadline(deadline)
            parts = os.fsdecode(encoded).split("/")
            same(evidence[encoded], inspect(anchor, parts, deadline, read_content=False))
        with open_root(root) as current:
            same(root_identity, file_identity(os.fstat(current)))
    check_deadline(deadline)
    return {"repository": str(root), "branch": branch, "head": head,
            "fingerprint": digest.hexdigest(), "source_files": len(files)}
