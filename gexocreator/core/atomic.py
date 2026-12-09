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
import contextlib, json, os, re, shutil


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


def _alive(pid: int) -> bool:
    """Whether the process that would own a part file is still running.

    A part file is garbage the moment its writer is gone - a kill cannot run the cleanup - and it is someone
    else's work in progress while the writer lives. So the pid decides, never the age of the file: a part file
    is only ever swept when nobody alive can still finish it. On Windows os.kill cannot ask this question
    without terminating the process, so the probe goes through OpenProcess and anything it cannot answer
    counts as alive, which leaves a stray file rather than deleting a live one."""
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            SYNCHRONIZE = 0x00100000
            h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        except Exception:
            return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True
    # A killed process stays a zombie until someone waits on it, and a zombie still answers signal 0 while
    # being unable to write another byte. Measured after kill -9 of a writer: ps said state Z, os.kill said
    # alive, and the part it left survived the sweep. Read the state where the system publishes it.
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8", errors="replace") as f:
            state = f.read().rsplit(")", 1)[1].split()[0]
        return state != "Z"
    except (OSError, IndexError):
        return True


# Whatever follows ".part" belongs to the same writer: the renderer mixes its audio beside the part
# video, so a killed render leaves ".Foo.1234.part.mp4.audio.wav" as well as ".Foo.1234.part.mp4".
_PART = re.compile(r"^\.(?P<stem>.*)\.(?P<pid>\d+)\.part(?P<ext>.*)$")


def _parts_of(folder: str, stem: str = None):
    """Part files in a folder, optionally only those belonging to one target's stem."""
    out = []
    try:
        names = os.listdir(folder or ".")
    except OSError:
        return out
    for n in names:
        m = _PART.match(n)
        if not m:
            continue
        if stem is not None and m.group("stem") != stem:
            continue
        out.append((os.path.join(folder, n), int(m.group("pid"))))
    return out


def sweep_parts(path: str) -> list:
    """Remove the part files left beside `path` by writers that are gone. Returns what was removed."""
    d, n = os.path.split(path)
    stem, _ = os.path.splitext(n)
    gone = []
    for f, pid in _parts_of(d, stem):
        if _alive(pid):
            continue
        _remove(f)
        gone.append(f)
    return gone


def sweep_dir(folder: str) -> list:
    """Remove every part file in a folder whose writer is gone, whatever target it belonged to.

    The renderer's part file lives beside the video, and a project folder is the one place that knows about
    every file a killed run could have left in it. This is called when a project is saved there, so a stray
    part from a killed render is cleared without waiting for that same render to be started again."""
    gone = []
    for f, pid in _parts_of(folder):
        if _alive(pid):
            continue
        _remove(f)
        gone.append(f)
    return gone


@contextlib.contextmanager
def staging(path: str, mode: int = None):
    """A temp path beside `path` that becomes `path` only if the block finishes without raising."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    sweep_parts(path)          # anything a killed writer left for this same target is not worth keeping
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
