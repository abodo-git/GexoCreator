"""Write a file a person will open in one step: a part file, moved into place only when it is finished.

Every deliverable here used to be written straight through to its own name, so a crash or a kill left a
valid-looking file with the right name and part of the contents: a quarter of a video, half a project, a
wav holding the head of one line, a cover with no picture in it. Nothing in the app could tell the user
which of the files in their folder was one of those, and the app's own "open this folder" button pointed
at them. A part file that is moved on success and removed on failure keeps the folder as honest as the
project state already was.

The move is os.replace in the same directory, which is atomic: the name holds either the previous file or
the finished one, never half of either. The bytes are flushed to the disk before the name changes, so a
power cut cannot leave a renamed file with nothing behind it.
"""
from __future__ import annotations
import contextlib, json, os, shutil


def part_path(path: str) -> str:
    """The temp name beside a deliverable, keeping its extension so a writer that guesses the format from
    the name (ffmpeg, PIL) still writes the right one."""
    d, n = os.path.split(path)
    stem, ext = os.path.splitext(n)
    return os.path.join(d, f".{stem}.{os.getpid()}.part{ext}")


def _sync(path: str) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


@contextlib.contextmanager
def staging(path: str, mode: int = None):
    """A temp path beside `path` that becomes `path` only if the block finishes without raising."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = part_path(path)
    try:
        yield tmp
        _sync(tmp)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        _remove(tmp)
        raise


def write_text(path: str, text: str, encoding: str = "utf-8", newline: str = None, mode: int = None) -> str:
    with staging(path, mode) as tmp:
        with open(tmp, "w", encoding=encoding, newline=newline) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    return path


def write_bytes(path: str, data: bytes, mode: int = None) -> str:
    with staging(path, mode) as tmp:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    return path


def write_json(path: str, obj, **kw) -> str:
    kw.setdefault("ensure_ascii", False)
    with staging(path) as tmp:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, **kw)
            f.flush()
            os.fsync(f.fileno())
    return path


def copy(src: str, dst: str, meta: bool = False) -> str:
    """Copy a finished file into place. `meta` keeps its timestamps, which the export pack wants so the
    pack's files carry the moment they were rendered."""
    with staging(dst) as tmp:
        (shutil.copy2 if meta else shutil.copyfile)(src, tmp)
        _sync(tmp)
    return dst
