"""Lockfile schema, serialization, and file hashing utilities."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

ScopeType = Literal["verified", "excluded", "grey"]
SCHEMA_VERSION = 1


@dataclass
class SourceInfo:
    direct_url: str | None = None
    oa_url: str | None = None
    landing_url: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "direct_url": self.direct_url,
            "oa_url": self.oa_url,
            "landing_url": self.landing_url,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SourceInfo:
        if not data:
            return cls()
        return cls(
            direct_url=data.get("direct_url"),
            oa_url=data.get("oa_url"),
            landing_url=data.get("landing_url"),
        )


@dataclass
class LockEntry:
    citekey: str
    scope: ScopeType
    filename: str
    title: str = ""
    tier: str | None = None
    year: int | None = None
    doi: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    sources: SourceInfo = field(default_factory=SourceInfo)

    def to_dict(self) -> dict[str, Any]:
        return {
            "citekey": self.citekey,
            "scope": self.scope,
            "tier": self.tier,
            "title": self.title,
            "year": self.year,
            "doi": self.doi,
            "filename": self.filename,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "sources": self.sources.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LockEntry:
        raw_scope = data.get("scope", "verified")
        scope: ScopeType = (
            raw_scope if raw_scope in ("verified", "excluded", "grey") else "verified"
        )
        return cls(
            citekey=data["citekey"],
            scope=scope,
            tier=data.get("tier"),
            title=data.get("title", ""),
            year=data.get("year"),
            doi=data.get("doi"),
            filename=data["filename"],
            sha256=data.get("sha256"),
            size_bytes=data.get("size_bytes"),
            sources=SourceInfo.from_dict(data.get("sources")),
        )


@dataclass
class Lockfile:
    schema_version: int = SCHEMA_VERSION
    generated_at: str = field(
        default_factory=lambda: datetime.now(UTC).astimezone().isoformat(timespec="seconds")
    )
    entries: list[LockEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Lockfile:
        return cls(
            schema_version=data.get("schema_version", SCHEMA_VERSION),
            generated_at=data.get("generated_at", ""),
            entries=[LockEntry.from_dict(item) for item in data.get("entries", [])],
        )

    def by_citekey(self) -> dict[str, LockEntry]:
        return {e.citekey: e for e in self.entries}

    def by_filename(self) -> dict[str, LockEntry]:
        return {e.filename: e for e in self.entries}


def compute_sha256(path: Path, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def load_lockfile(path: Path) -> Lockfile | None:
    """Load lockfile JSON if it exists."""
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Lockfile.from_dict(raw)


def save_lockfile(lockfile: Lockfile, path: Path) -> None:
    """Write lockfile JSON with deterministic formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(lockfile.to_dict(), indent=2, ensure_ascii=False) + "\n"
    path.write_text(content, encoding="utf-8")
