import contextlib
import difflib
import hashlib
import os
import re
import stat
import uuid
from pathlib import Path, PurePosixPath

from .state import UserError, atomic_write, private_dir

CONFIG_EXTENSIONS = {".ini", ".cfg", ".conf", ".json", ".toml", ".yaml", ".yml", ".properties", ".vdf", ".xml", ".txt"}
TEXT_EXTENSIONS = CONFIG_EXTENSIONS | {".log", ".out"}
HIDDEN_ALLOWED = {".minecraft", ".local", ".var"}
PRIVATE_NAME = re.compile(
    r"(?:account|authoriz|browser|cache|cookie|credential|login|password|secret|session|token|vault|"
    r"webstorage|wallet|keyring|ssh|gnupg|(?:^|[_.-])keys?(?:$|[_.-]))", re.I
)
PRIVATE_DATA = re.compile(
    r"(?im)^.*(?:password|passwd|authorization|access[_ -]?token|refresh[_ -]?token|"
    r"api[_ -]?key|client[_ -]?secret|cookie|session[_ -]?id|private[_ -]?key)\s*[\"']?\s*[:=].*$"
    r"|^.*(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer [\w.=-]{12,}|(?:sk-|ghp_|github_pat_)[\w-]{12,}|"
    r"AIza[\w-]{25,}|eyJ[\w=-]+\.[\w=-]+\.[\w=-]+).*$"
)
DIRECTORY_FLAGS = getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | os.O_RDONLY
FILE_FLAGS = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | os.O_RDONLY
MAX_FILE = 128 * 1024


def safe_parts(relative, directory=False):
    if not isinstance(relative, str) or len(relative) > 600 or "\\" in relative or "\x00" in relative:
        raise UserError("Use a relative path inside a DeckMate file location.")
    if relative == "." and directory:
        return []
    parts = relative.split("/")
    if any(not p or p in {".", ".."} or PRIVATE_NAME.search(p)
           or (p.startswith(".") and p not in HIDDEN_ALLOWED) for p in parts):
        raise UserError("That path is outside the permitted files or resembles a private file.")
    return parts


@contextlib.contextmanager
def open_directory(root, parts=()):
    if os.name != "posix" or not root.is_absolute():
        raise UserError("Secure file operations require Linux.")
    current = os.open("/", DIRECTORY_FLAGS)
    try:
        for part in (*root.parts[1:], *parts):
            child = os.open(part, DIRECTORY_FLAGS, dir_fd=current)
            os.close(current)
            current = child
        yield current
    except OSError as error:
        raise UserError("The directory is unavailable or includes a symbolic link.") from error
    finally:
        os.close(current)


def file_data(directory, name, tail=False):
    try:
        fd = os.open(name, FILE_FLAGS, dir_fd=directory)
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
                raise UserError("Only regular files owned by the Gaming Mode user can be shared.")
            if info.st_size > MAX_FILE:
                if not tail:
                    raise UserError("The file is too large for a configuration edit.")
                file.seek(-MAX_FILE, os.SEEK_END)
            return file.read(MAX_FILE + 1), info
    except OSError as error:
        raise UserError("The file is unavailable or includes a symbolic link.") from error


def decode(data):
    if b"\0" in data:
        raise UserError("Only plain-text files can be shared.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UserError("The file is not UTF-8 text.") from error


def check_extension(name, allowed):
    if PurePosixPath(name).suffix.lower() not in allowed:
        raise UserError("That file type is outside DeckMate's text-file allowlist.")


def read_text(root, path):
    *parents, name = safe_parts(path)
    check_extension(name, TEXT_EXTENSIONS)
    with open_directory(root, parents) as directory:
        data, info = file_data(directory, name, tail=True)
    if info.st_size > MAX_FILE:
        data = data.partition(b"\n")[2]
    text = PRIVATE_DATA.sub("[redacted credential-like line]", decode(data[-MAX_FILE:]))
    return {"text": text[-14000:], "truncated": info.st_size > len(data) or len(text) > 14000,
            "untrusted": True}


def list_files(root, path):
    parts = safe_parts(path, directory=True)
    result = []
    with open_directory(root, parts) as directory:
        with os.scandir(directory) as rows:
            for entry in rows:
                try:
                    safe_parts(entry.name)
                    if entry.is_dir(follow_symlinks=False):
                        result.append({"name": entry.name, "directory": True})
                    elif entry.is_file(follow_symlinks=False) and Path(entry.name).suffix.lower() in TEXT_EXTENSIONS:
                        result.append({"name": entry.name, "bytes": entry.stat(follow_symlinks=False).st_size})
                except (UserError, OSError):
                    continue
                if len(result) >= 100:
                    break
    return sorted(result, key=lambda item: item["name"].casefold())


def large_files(root):
    found, remaining, scanned = [], [(".", 0)], 0
    while remaining and scanned < 4000:
        path, depth = remaining.pop()
        try:
            with open_directory(root, safe_parts(path, directory=True)) as directory:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if scanned >= 4000:
                            break
                        scanned += 1
                        try:
                            safe_parts(entry.name)
                            relative = entry.name if path == "." else f"{path}/{entry.name}"
                            if depth < 6 and entry.is_dir(follow_symlinks=False):
                                remaining.append((relative, depth + 1))
                            elif entry.is_file(follow_symlinks=False):
                                size = entry.stat(follow_symlinks=False).st_size
                                if size >= 10 * 1024 * 1024:
                                    found.append({"path": relative, "bytes": size})
                        except (OSError, UserError):
                            continue
        except UserError:
            continue
    return {"files": sorted(found, key=lambda item: -item["bytes"])[:20], "entries_sampled": scanned,
            "limits": "4000 entries, depth 6, files at least 10 MiB"}


def config_plan(root, path, before, after):
    if not isinstance(before, str) or not isinstance(after, str) or not before or before == after:
        raise UserError("Specify one exact piece of text to replace and its new value.")
    if max(len(before), len(after)) > 4000 or "\0" in after:
        raise UserError("The requested edit is too large or contains invalid text.")
    *parents, name = safe_parts(path)
    check_extension(name, CONFIG_EXTENSIONS)
    with open_directory(root, parents) as directory:
        data, _ = file_data(directory, name)
    original = decode(data)
    if original.count(before) != 1:
        raise UserError("The old text must occur exactly once. Read the latest file and try again.")
    updated = original.replace(before, after, 1)
    if PRIVATE_DATA.search(original) or PRIVATE_DATA.search(updated):
        raise UserError("DeckMate cannot edit a file containing credential-like values.")
    diff = "".join(difflib.unified_diff(original.splitlines(True), updated.splitlines(True), "Before", "After"))
    if len(diff) > 7000:
        raise UserError("The configuration diff is too large for safe review. Use a smaller edit.")
    return original.encode(), updated.encode(), diff


def atomic_at(directory, name, data, mode, verify, create_only=False):
    temporary = f".deckmate-{uuid.uuid4().hex}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode & 0o777, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        verify()
        if create_only:
            os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        else:
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass


def commit_config(root, path, original, updated, backup_directory):
    *parents, name = safe_parts(path)
    with open_directory(root, parents) as directory:
        current, info = file_data(directory, name)
        if current != original:
            raise UserError("The file changed during approval. Request a new diff.")
        backup = private_dir(backup_directory) / f"{uuid.uuid4().hex}-{name}"
        atomic_write(backup, original)

        def verify_unchanged():
            latest, metadata = file_data(directory, name)
            if latest != original or metadata.st_ino != info.st_ino:
                raise UserError("The file changed during backup. Request a new diff.")

        atomic_at(directory, name, updated, info.st_mode, verify_unchanged)
        verified, _ = file_data(directory, name)
        if verified != updated:
            raise UserError("The edit could not be verified. A backup is available in DeckMate storage.")
    return {"verified": True, "backup": backup.name, "sha256": hashlib.sha256(updated).hexdigest()}
