"""Workspace discovery, refman.toml manifest loading, and local user configuration."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_EMAIL = "refman@users.noreply.github.com"
DEFAULT_FILENAME_TEMPLATE = "{citekey}.pdf"
MANIFEST_FILENAME = "refman.toml"
LOCAL_CONFIG_FILENAME = ".refman.local.toml"

COMMON_BIB_CANDIDATES = (
    "references.bib",
    "bibliography.bib",
    "refs.bib",
    "document/references.bib",
    "paper/references.bib",
    "thesis/references.bib",
)
COMMON_REF_DIR_CANDIDATES = ("references", "papers", "pdfs", "literature")
COMMON_CATALOG_CANDIDATES = ("research/01-search-protocol.md", "01-search-protocol.md")
COMMON_NOTES_CANDIDATES = ("research/notes", "notes")


@dataclass(frozen=True)
class RepoPaths:
    root: Path
    references_dir: Path
    bib_paths: tuple[Path, ...] = field(default_factory=tuple)
    protocol_path: Path | None = None
    notes_dir: Path | None = None
    lockfile_path: Path = field(default_factory=lambda: Path("references.lock.json"))
    manifest_path: Path = field(default_factory=lambda: Path(MANIFEST_FILENAME))
    local_config_path: Path = field(default_factory=lambda: Path(LOCAL_CONFIG_FILENAME))
    filename_template: str = DEFAULT_FILENAME_TEMPLATE

    @classmethod
    def from_root(cls, root: Path) -> RepoPaths:
        resolved = root.resolve()
        manifest_path = resolved / MANIFEST_FILENAME
        local_config_path = resolved / LOCAL_CONFIG_FILENAME

        if manifest_path.exists():
            return cls._from_manifest(resolved, manifest_path, local_config_path)
        return cls._auto_detect(resolved, manifest_path, local_config_path)

    @classmethod
    def _from_manifest(
        cls,
        root: Path,
        manifest_path: Path,
        local_config_path: Path,
    ) -> RepoPaths:
        with manifest_path.open("rb") as handle:
            data = tomllib.load(handle)

        project = data.get("project") or {}
        sources = data.get("sources") or {}

        ref_dir_raw = str(project.get("references_dir", "references")).strip() or "references"
        lockfile_raw = (
            str(project.get("lockfile", "references.lock.json")).strip() or "references.lock.json"
        )
        filename_template = (
            str(project.get("filename_template", DEFAULT_FILENAME_TEMPLATE)).strip()
            or DEFAULT_FILENAME_TEMPLATE
        )

        raw_bib = sources.get("bibtex", [])
        if isinstance(raw_bib, str):
            raw_bib_list = [raw_bib] if raw_bib.strip() else []
        elif isinstance(raw_bib, list):
            raw_bib_list = [str(item).strip() for item in raw_bib if str(item).strip()]
        else:
            raw_bib_list = []

        bib_paths = tuple((root / p).resolve() for p in raw_bib_list)

        raw_catalog = str(sources.get("catalog", "") or "").strip()
        protocol_path = (root / raw_catalog).resolve() if raw_catalog else None

        raw_notes = str(sources.get("notes_dir", "") or "").strip()
        notes_dir = (root / raw_notes).resolve() if raw_notes else None

        return cls(
            root=root,
            references_dir=(root / ref_dir_raw).resolve(),
            bib_paths=bib_paths,
            protocol_path=protocol_path,
            notes_dir=notes_dir,
            lockfile_path=(root / lockfile_raw).resolve(),
            manifest_path=manifest_path,
            local_config_path=local_config_path,
            filename_template=filename_template,
        )

    @classmethod
    def _auto_detect(
        cls,
        root: Path,
        manifest_path: Path,
        local_config_path: Path,
    ) -> RepoPaths:
        bib_paths = tuple(
            (root / candidate).resolve()
            for candidate in COMMON_BIB_CANDIDATES
            if (root / candidate).exists()
        )
        if not bib_paths:
            discovered = sorted(root.glob("*.bib"))
            bib_paths = tuple(p.resolve() for p in discovered)

        ref_dir = root / "references"
        for candidate in COMMON_REF_DIR_CANDIDATES:
            if (root / candidate).is_dir():
                ref_dir = root / candidate
                break

        protocol_path: Path | None = None
        for candidate in COMMON_CATALOG_CANDIDATES:
            if (root / candidate).is_file():
                protocol_path = (root / candidate).resolve()
                break

        notes_dir: Path | None = None
        for candidate in COMMON_NOTES_CANDIDATES:
            if (root / candidate).is_dir():
                notes_dir = (root / candidate).resolve()
                break

        return cls(
            root=root,
            references_dir=ref_dir.resolve(),
            bib_paths=bib_paths,
            protocol_path=protocol_path,
            notes_dir=notes_dir,
            lockfile_path=(root / "references.lock.json").resolve(),
            manifest_path=manifest_path,
            local_config_path=local_config_path,
            filename_template=DEFAULT_FILENAME_TEMPLATE,
        )


@dataclass(frozen=True)
class RefmanConfig:
    email: str = DEFAULT_EMAIL
    mirror: str | None = None


def find_repo_root(start: Path | None = None) -> Path:
    """Walk upward from start (or cwd) to locate a refman workspace or Git repository root."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / MANIFEST_FILENAME).exists() or (
            candidate / "references.lock.json"
        ).exists():
            return candidate
    for candidate in (current, *current.parents):
        for bib in COMMON_BIB_CANDIDATES:
            if (candidate / bib).exists():
                return candidate
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def load_config(paths: RepoPaths) -> RefmanConfig:
    """Load optional .refman.local.toml and override with environment variables."""
    email = DEFAULT_EMAIL
    mirror: str | None = None

    if paths.local_config_path.exists():
        with paths.local_config_path.open("rb") as handle:
            data = tomllib.load(handle)
        if isinstance(data.get("email"), str) and data["email"].strip():
            email = data["email"].strip()
        if isinstance(data.get("mirror"), str) and data["mirror"].strip():
            mirror = data["mirror"].strip()

    env_email = os.environ.get("REFMAN_EMAIL", "").strip()
    if env_email:
        email = env_email

    env_mirror = os.environ.get("REFMAN_MIRROR", "").strip()
    if env_mirror:
        mirror = env_mirror

    return RefmanConfig(email=email, mirror=mirror)


def render_manifest_toml(paths: RepoPaths) -> str:
    """Render a clean refman.toml manifest relative to paths.root."""

    def _rel(p: Path) -> str:
        try:
            return p.relative_to(paths.root).as_posix()
        except ValueError:
            return p.as_posix()

    bib_list = ", ".join(f'"{_rel(p)}"' for p in paths.bib_paths)
    lines = [
        "[project]",
        f'references_dir = "{_rel(paths.references_dir)}"',
        f'lockfile = "{_rel(paths.lockfile_path)}"',
        f'filename_template = "{paths.filename_template}"',
        "",
        "[sources]",
        f"bibtex = [{bib_list}]",
    ]
    if paths.protocol_path:
        lines.append(f'catalog = "{_rel(paths.protocol_path)}"')
    else:
        lines.append('# catalog = "research/01-search-protocol.md"')
    if paths.notes_dir:
        lines.append(f'notes_dir = "{_rel(paths.notes_dir)}"')
    else:
        lines.append('# notes_dir = "research/notes"')
    return "\n".join(lines) + "\n"
