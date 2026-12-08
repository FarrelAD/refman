"""End-to-end CLI tests for standalone refman."""

from pathlib import Path

from typer.testing import CliRunner

from refman.cli import app
from refman.schema import load_lockfile

runner = CliRunner()


def test_bibtex_only_init_lock_push_install(tmp_path: Path) -> None:
    repo = tmp_path / "thesis"
    (repo / "references").mkdir(parents=True)
    (repo / "references.bib").write_text(
        """@article{smith2026solo,
    author = {Smith, Alice},
    title = {A BibTeX-Only Paper},
    year = {2026},
    doi = {10.1234/solo.2026}
}
""",
        encoding="utf-8",
    )
    pdf_path = repo / "references" / "smith2026solo.pdf"
    pdf_path.write_bytes(b"%PDF-1.7\nsolo paper content")

    # 1. refman init
    res_init = runner.invoke(app, ["init", "--root", str(repo)])
    assert res_init.exit_code == 0, res_init.stdout
    assert (repo / "refman.toml").exists()

    # 2. refman lock (works with BibTeX alone)
    res_lock = runner.invoke(app, ["lock", "--root", str(repo)])
    assert res_lock.exit_code == 0, res_lock.stdout
    lockfile = load_lockfile(repo / "references.lock.json")
    assert lockfile is not None
    assert len(lockfile.entries) == 1
    assert lockfile.entries[0].filename == "smith2026solo.pdf"
    assert lockfile.entries[0].sha256 is not None

    # 3. refman status
    res_status = runner.invoke(app, ["status", "--root", str(repo)])
    assert res_status.exit_code == 0
    assert "INSTALLED" in res_status.stdout

    # 4. refman push -> delete -> refman install --no-oa
    mirror = tmp_path / "mirror"
    res_push = runner.invoke(app, ["push", "--mirror", str(mirror), "--root", str(repo)])
    assert res_push.exit_code == 0, res_push.stdout

    pdf_path.unlink()
    res_install = runner.invoke(
        app, ["install", "--no-oa", "--mirror", str(mirror), "--root", str(repo)]
    )
    assert res_install.exit_code == 0, res_install.stdout
    assert pdf_path.exists()
    assert "INSTALLED" in res_install.stdout


def test_notes_and_bib_drift_warnings(tmp_path: Path) -> None:
    repo = tmp_path / "research_repo"
    (repo / "document").mkdir(parents=True)
    (repo / "research" / "notes").mkdir(parents=True)
    (repo / "references").mkdir(parents=True)

    (repo / "document" / "references.bib").write_text(
        "@article{bibonly2026, title={Bib Only}, year={2026}}\n",
        encoding="utf-8",
    )
    (repo / "research" / "notes" / "noteonly2026.md").write_text(
        """---
citekey: noteonly2026
title: Note Only Paper
year: 2026
doi: 10.5555/note.2026
pdf: references/Note Only.pdf
---
""",
        encoding="utf-8",
    )
    (repo / "references" / "Note Only.pdf").write_bytes(b"%PDF-1.7\nnote pdf")

    assert runner.invoke(app, ["lock", "--root", str(repo)]).exit_code == 0

    lockfile = load_lockfile(repo / "references.lock.json")
    assert lockfile is not None
    assert set(lockfile.by_citekey().keys()) == {"bibonly2026", "noteonly2026"}

    res_status = runner.invoke(app, ["status", "--root", str(repo)])
    assert res_status.exit_code == 0
    assert "Notes missing from BibTeX" in res_status.stdout
    assert "noteonly2026" in res_status.stdout
    assert "BibTeX entries missing a reading note" in res_status.stdout
    assert "bibonly2026" in res_status.stdout
