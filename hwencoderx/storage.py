"""Exclusive publication, space accounting and leftovers of interrupted jobs."""
import errno
import os
import re
import shutil
import tempfile
from pathlib import Path

MARGIN = 100 * 1024**2
JOB_FILE = re.compile(r'\.([a-f0-9]{32})\.partial\.(?:mkv|mp4)')
JOB_FOLDER = re.compile(r'\.(?:([a-f0-9]{32})\.hdr|iso-([a-f0-9]{32}))-[a-z0-9_]{8}')
WORK_FOLDER = re.compile(r'(?:hx-(?:perceptual|preview-quality|calibrate|rate-probe|nvenc-motion|vbr-probe)'
                         r'|hwencoderx-(?:hdr-)?probe)-[a-z0-9_]{8}')


def flush(path):
    """Wait until a file or the names of a folder are on the disk. An error means that they may not be."""
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    except OSError as exc:
        # Some shares do not have this operation.
        if exc.errno not in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP):
            raise
    finally:
        os.close(descriptor)


def place(source, target):
    """Give a finished file its final name without ever replacing another file.

    Disks without hard links (exFAT, some FUSE and CIFS mounts) reserve the
    name with an exclusive empty file first. Returns whether source was moved.
    """
    try:
        os.link(source, target)
        return False
    except FileExistsError:
        raise
    except OSError:
        os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
    try:
        os.replace(source, target)
    except OSError:
        Path(target).unlink()
        raise
    return True


def disk_usage(folder):
    folder = Path(folder)
    while not folder.exists():
        folder = folder.parent
    return shutil.disk_usage(folder)


def job_bytes(folders, ident):
    """Bytes already written by one job in its working folders."""
    total = 0
    for folder in folders:
        try:
            entries = [e for e in os.scandir(folder) if e.name.startswith(('.' + ident + '.', '.iso-' + ident + '-'))]
            for entry in entries:
                files = [entry] if entry.is_file(follow_symlinks=False) else os.scandir(entry.path)
                total += sum(item.stat(follow_symlinks=False).st_size for item in files)
        except OSError:
            continue
    return total


def clean_output(root, known, active, lock):
    """Remove partial files of known jobs that are not running."""
    for folder, directories, files in os.walk(root):
        for name in [name for name in directories if JOB_FOLDER.fullmatch(name)]:
            directories.remove(name)
            ident = next(filter(None, JOB_FOLDER.fullmatch(name).groups()))
            path = Path(folder) / name
            with lock:
                if ident in known and ident not in active and not path.is_symlink():
                    shutil.rmtree(path, ignore_errors=True)
        for name in files:
            match = JOB_FILE.fullmatch(name)
            if not match or match.group(1) not in known:
                continue
            path = Path(folder) / name
            with lock:
                try:
                    if match.group(1) not in active and not path.is_symlink():
                        path.unlink(missing_ok=True)
                except OSError:
                    continue


def clean_temporary(started):
    """Remove analysis folders created by an earlier run of the application."""
    for entry in os.scandir(tempfile.gettempdir()):
        try:
            if (WORK_FOLDER.fullmatch(entry.name) and entry.is_dir(follow_symlinks=False)
                    and entry.stat(follow_symlinks=False).st_uid == os.getuid()
                    and entry.stat(follow_symlinks=False).st_mtime < started):
                shutil.rmtree(entry.path, ignore_errors=True)
        except OSError:
            continue
