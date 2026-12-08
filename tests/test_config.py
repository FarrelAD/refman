"""Tests for refman.toml manifest loading and workspace auto-detection."""

from pathlib import Path

import pytest

from refman.config import RepoPaths, load_config, render_manifest_toml


def test_auto_detect_standard_layout(tmp_path: Path) -> None:
    (tmp_path / "references.bib").write_text("", encoding="utf-8")
    (tmp_path / "papers").mkdir()

    paths = RepoPaths.from_root(tmp_path)
    assert paths.bib_paths == ((tmp_path / "references.bib").resolve(),)
    assert paths.references_dir == (tmp_path / "papers").resolve()
    assert paths.protocol_path is None
    assert paths.notes_dir is None


def test_manifest_overrides_defaults(tmp_path: Path) -> None:
    (tmp_path / "refman.toml").write_text(
        """
[project]
references_dir = "pdfs"
lockfile = "refs.lock.json"
filename_template = "{year}_{citekey}.pdf"

[sources]
bibtex = ["bib/a.bib", "bib/b.bib"]
catalog = "docs/catalog.md"
notes_dir = "notes"
""",
        encoding="utf-8",
    )

    paths = RepoPaths.from_root(tmp_path)
    assert paths.references_dir == (tmp_path / "pdfs").resolve()
    assert paths.lockfile_path == (tmp_path / "refs.lock.json").resolve()
    assert paths.filename_template == "{year}_{citekey}.pdf"
    assert len(paths.bib_paths) == 2
    assert paths.protocol_path == (tmp_path / "docs" / "catalog.md").resolve()
    assert paths.notes_dir == (tmp_path / "notes").resolve()


def test_local_config_and_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".refman.local.toml").write_text(
        'email = "alice@example.edu"\nmirror = "gdrive:Refs"\n',
        encoding="utf-8",
    )
    paths = RepoPaths.from_root(tmp_path)

    cfg = load_config(paths)
    assert cfg.email == "alice@example.edu"
    assert cfg.mirror == "gdrive:Refs"

    monkeypatch.setenv("REFMAN_MIRROR", "onedrive:Backup")
    cfg_env = load_config(paths)
    assert cfg_env.mirror == "onedrive:Backup"


def test_render_manifest_toml(tmp_path: Path) -> None:
    (tmp_path / "references.bib").write_text("", encoding="utf-8")
    (tmp_path / "references").mkdir()
    paths = RepoPaths.from_root(tmp_path)
    rendered = render_manifest_toml(paths)
    assert 'references_dir = "references"' in rendered
    assert 'bibtex = ["references.bib"]' in rendered
