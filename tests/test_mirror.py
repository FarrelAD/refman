"""Tests for local folder and rclone private mirror backends."""

from pathlib import Path
from unittest.mock import patch

from refman.mirror import fetch_from_mirror, is_rclone_remote, push_to_mirror
from refman.schema import LockEntry, compute_sha256


def test_is_rclone_remote_detection() -> None:
    assert is_rclone_remote("gdrive:Thesis-Refs")
    assert is_rclone_remote("onedrive:skripsi/refs")
    assert not is_rclone_remote(r"C:\Users\User\OneDrive\Refs")
    assert not is_rclone_remote("D:/Backups/Refs")
    assert not is_rclone_remote("/mnt/backup/refs")
    assert not is_rclone_remote("./local-mirror")


def test_local_mirror_push_and_fetch(tmp_path: Path) -> None:
    src = tmp_path / "src" / "sample.pdf"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"%PDF-1.7\nhello world")
    sha = compute_sha256(src)

    entry = LockEntry(
        citekey="sample2026test",
        scope="verified",
        filename="sample.pdf",
        sha256=sha,
    )
    mirror_dir = tmp_path / "mirror"

    push_res = push_to_mirror(entry, src, str(mirror_dir))
    assert push_res.ok
    assert (mirror_dir / "blobs" / f"{sha}.pdf").exists()

    dest = tmp_path / "restored" / "sample.pdf"
    fetch_res = fetch_from_mirror(entry, dest, str(mirror_dir))
    assert fetch_res.ok
    assert compute_sha256(dest) == sha


def test_rclone_mirror_invokes_copyto(tmp_path: Path) -> None:
    src = tmp_path / "sample.pdf"
    src.write_bytes(b"%PDF-1.7\ncontent")
    sha = compute_sha256(src)
    entry = LockEntry(
        citekey="sample2026test",
        scope="verified",
        filename="sample.pdf",
        sha256=sha,
    )

    with (
        patch("refman.mirror.shutil.which", return_value="rclone"),
        patch("refman.mirror.subprocess.run") as mock_run,
    ):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = ""
        mock_run.return_value.stderr = ""

        res = push_to_mirror(entry, src, "gdrive:ThesisRefs")
        assert res.ok
        args = mock_run.call_args[0][0]
        assert args == ["rclone", "copyto", str(src), f"gdrive:ThesisRefs/blobs/{sha}.pdf"]
