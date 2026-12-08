"""Build, smoke-test, and optionally archive a standalone refman executable via PyInstaller."""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINT = ROOT / "src" / "refman" / "__main__.py"
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build" / "pyinstaller"


def default_target_triple() -> str:
    """Infer a Rust-style target triple for the current host machine."""
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch_map = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "arm64": "aarch64",
        "aarch64": "aarch64",
    }
    arch = arch_map.get(machine, machine)
    if system == "windows":
        return f"{arch}-pc-windows-msvc"
    if system == "darwin":
        return f"{arch}-apple-darwin"
    if system == "linux":
        return f"{arch}-unknown-linux-gnu"
    return f"{arch}-{system}"


def build_executable() -> Path:
    """Invoke PyInstaller to produce a single-file standalone executable."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--name",
        "refman",
        "--clean",
        "--noconfirm",
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR),
        "--specpath",
        str(BUILD_DIR),
        "--paths",
        str(ROOT / "src"),
        "--collect-submodules",
        "rich._unicode_data",
        "--collect-data",
        "certifi",
        str(ENTRYPOINT),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)  # noqa: S603

    exe_name = "refman.exe" if platform.system() == "Windows" else "refman"
    binary_path = DIST_DIR / exe_name
    if not binary_path.is_file():
        raise FileNotFoundError(f"Expected built binary not found at {binary_path}")
    return binary_path


def smoke_test(binary_path: Path) -> None:
    """Run offline end-to-end smoke checks against the standalone binary."""
    for args in (["--version"], ["--help"]):
        res = subprocess.run(  # noqa: S603
            [str(binary_path), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        if not res.stdout.strip():
            raise RuntimeError(f"Empty output from {binary_path.name} {' '.join(args)}")

    with tempfile.TemporaryDirectory(prefix="refman-smoke-") as tmp:
        repo = Path(tmp)
        (repo / "references.bib").write_text(
            "@article{smoke2026, title={Smoke Test}, year={2026}, doi={10.1000/smoke}}\n",
            encoding="utf-8",
        )
        refs_dir = repo / "references"
        refs_dir.mkdir()
        (refs_dir / "smoke2026.pdf").write_bytes(b"%PDF-1.7\nsmoke-test-content\n")

        for subcmd in (
            ["init", "--root", str(repo)],
            ["lock", "--root", str(repo)],
            ["status", "--root", str(repo)],
        ):
            res = subprocess.run(  # noqa: S603
                [str(binary_path), *subcmd],
                capture_output=True,
                text=True,
                check=True,
            )
            if subcmd[0] == "status" and "INSTALLED" not in res.stdout:
                raise RuntimeError(f"Expected INSTALLED in status output, got:\n{res.stdout}")

    print(f"Smoke test passed for {binary_path} ({binary_path.stat().st_size:,} bytes)")


def create_archive(binary_path: Path, target: str) -> Path:
    """Package the standalone executable into a platform-appropriate archive."""
    if "windows" in target:
        archive_path = DIST_DIR / f"refman-{target}.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(binary_path, arcname=binary_path.name)
    else:
        archive_path = DIST_DIR / f"refman-{target}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tf:
            tf.add(binary_path, arcname=binary_path.name)

    print(f"Created archive: {archive_path} ({archive_path.stat().st_size:,} bytes)")
    return archive_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone refman executable.")
    parser.add_argument(
        "--target",
        default=default_target_triple(),
        help="Target triple used for archive naming (default: auto-detected).",
    )
    parser.add_argument(
        "--archive",
        action="store_true",
        help="Also package the built binary as a .zip (Windows) or .tar.gz (Unix).",
    )
    parser.add_argument(
        "--skip-smoke-test",
        action="store_true",
        help="Skip running smoke tests on the built binary.",
    )
    args = parser.parse_args()

    binary_path = build_executable()
    if not args.skip_smoke_test:
        smoke_test(binary_path)
    if args.archive:
        create_archive(binary_path, args.target)


if __name__ == "__main__":
    main()
