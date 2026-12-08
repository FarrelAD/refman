"""Optional private mirror backend supporting local folders and rclone remotes."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from refman.schema import LockEntry

RCLONE_REMOTE_RE = re.compile(r"^[A-Za-z0-9_-]{2,}:")


@dataclass
class MirrorResult:
    ok: bool
    detail: str


def is_rclone_remote(mirror: str) -> bool:
    """Return True if mirror is an rclone remote (e.g. 'gdrive:folder'), not a Windows path."""
    if re.match(r"^[A-Za-z]:[\\/]", mirror):
        return False
    return bool(RCLONE_REMOTE_RE.match(mirror))


def _blob_relpath(entry: LockEntry) -> str:
    ext = Path(entry.filename).suffix or ".pdf"
    if entry.sha256:
        return f"blobs/{entry.sha256}{ext}"
    return f"files/{entry.filename}"


def _rclone_join(remote_root: str, relpath: str) -> str:
    if remote_root.endswith(":") or remote_root.endswith("/"):
        return f"{remote_root}{relpath}"
    return f"{remote_root}/{relpath}"


def push_to_mirror(entry: LockEntry, src_path: Path, mirror: str) -> MirrorResult:
    """Upload or copy a local reference file into the configured private mirror."""
    if not src_path.exists():
        return MirrorResult(False, f"source file not found: {src_path}")

    relpath = _blob_relpath(entry)

    if is_rclone_remote(mirror):
        rclone = shutil.which("rclone")
        if not rclone:
            return MirrorResult(False, "rclone not found on PATH")
        dest_remote = _rclone_join(mirror, relpath)
        proc = subprocess.run(  # noqa: S603
            [rclone, "copyto", str(src_path), dest_remote],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip() or f"rclone exited {proc.returncode}"
            return MirrorResult(False, err)
        return MirrorResult(True, dest_remote)

    mirror_root = Path(mirror).expanduser()
    dest_path = mirror_root / relpath
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_path, dest_path)
    return MirrorResult(True, str(dest_path))


def fetch_from_mirror(entry: LockEntry, dest_path: Path, mirror: str) -> MirrorResult:
    """Restore a reference file from the configured private mirror."""
    candidates = [_blob_relpath(entry)]
    fallback = f"files/{entry.filename}"
    if fallback not in candidates:
        candidates.append(fallback)

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_name(dest_path.name + ".part")

    if is_rclone_remote(mirror):
        rclone = shutil.which("rclone")
        if not rclone:
            return MirrorResult(False, "rclone not found on PATH")
        for relpath in candidates:
            src_remote = _rclone_join(mirror, relpath)
            proc = subprocess.run(  # noqa: S603
                [rclone, "copyto", src_remote, str(part_path)],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0 and part_path.exists() and part_path.stat().st_size > 0:
                part_path.replace(dest_path)
                return MirrorResult(True, src_remote)
            part_path.unlink(missing_ok=True)
        return MirrorResult(False, "not found in rclone mirror")

    mirror_root = Path(mirror).expanduser()
    for relpath in candidates:
        src_path = mirror_root / relpath
        if src_path.exists() and src_path.is_file():
            shutil.copy2(src_path, part_path)
            part_path.replace(dest_path)
            return MirrorResult(True, str(src_path))

    return MirrorResult(False, "not found in local mirror")
