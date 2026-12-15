"""CLI entrypoint for refman."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from refman import __version__
from refman.config import (
    RepoPaths,
    find_repo_root,
    load_config,
    render_manifest_toml,
)
from refman.mirror import fetch_from_mirror, push_to_mirror
from refman.parsers import (
    BibEntry,
    parse_bibtex_files,
    parse_notes_dir,
    parse_search_protocol,
)
from refman.resolvers import (
    build_http_client,
    download_file,
    resolve_oa_pdf_candidates,
    resolve_oa_pdf_url,
)
from refman.schema import (
    LockEntry,
    Lockfile,
    SourceInfo,
    compute_sha256,
    load_lockfile,
    save_lockfile,
)

app = typer.Typer(
    name="refman",
    help="Package-manager-style lockfile and installer for git-ignored academic PDF references.",
    no_args_is_help=True,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"refman {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show version.",
        ),
    ] = None,
) -> None:
    """refman CLI."""


def _get_paths(root: Path | None) -> RepoPaths:
    repo_root = root.resolve() if root else find_repo_root()
    return RepoPaths.from_root(repo_root)


def _format_size(size_bytes: int | None) -> str:
    if size_bytes is None:
        return "-"
    if size_bytes >= 1_048_576:
        return f"{size_bytes / 1_048_576:.2f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def _filter_entries(
    entries: list[LockEntry],
    include_all: bool,
    only: list[str] | None = None,
) -> list[LockEntry]:
    if only:
        wanted = set(only)
        return [e for e in entries if e.citekey in wanted]
    if include_all:
        return list(entries)
    return [e for e in entries if e.scope == "verified"]


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name).strip()
    return cleaned or "reference.pdf"


def _resolve_bibtex_filename(
    bib: BibEntry,
    prev: LockEntry | None,
    paths: RepoPaths,
) -> str:
    if prev and prev.filename:
        return prev.filename
    if bib.file_hint:
        return bib.file_hint
    candidate_exact = paths.references_dir / f"{bib.citekey}.pdf"
    if candidate_exact.exists():
        return candidate_exact.name
    rendered = paths.filename_template.format(
        citekey=bib.citekey,
        year=bib.year if bib.year is not None else "nd",
    )
    return _sanitize_filename(rendered)


@app.command()
def init(
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing refman.toml if present."),
    ] = False,
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Target repository root (defaults to current directory)."),
    ] = None,
) -> None:
    """Detect workspace layout and generate a refman.toml manifest."""
    target_root = root.resolve() if root else Path.cwd().resolve()
    manifest_path = target_root / "refman.toml"
    if manifest_path.exists() and not force:
        console.print(
            f"[yellow]{manifest_path.name} already exists.[/yellow] Pass `--force` to overwrite."
        )
        raise typer.Exit(code=1)

    detected = RepoPaths._auto_detect(
        target_root,
        manifest_path,
        target_root / ".refman.local.toml",
    )
    content = render_manifest_toml(detected)
    manifest_path.write_text(content, encoding="utf-8")
    console.print(f"[green]Created[/green] {manifest_path}")
    console.print(content.rstrip())


@app.command()
def lock(
    resolve: Annotated[
        bool,
        typer.Option(
            "--resolve",
            help="Query legal OA APIs (Unpaywall/OpenAlex/EuropePMC/OJS) to cache PDF URLs.",
        ),
    ] = False,
    include_all: Annotated[
        bool,
        typer.Option(
            "--all",
            help="When used with --resolve, also resolve OA URLs for excluded/grey entries.",
        ),
    ] = False,
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Repository root path (auto-detected if omitted)."),
    ] = None,
) -> None:
    """Scan configured BibTeX, catalog, notes, and references/ to update references.lock.json."""
    paths = _get_paths(root)
    config = load_config(paths)
    existing = load_lockfile(paths.lockfile_path)
    existing_by_key = existing.by_citekey() if existing else {}

    bib_entries = parse_bibtex_files(paths.bib_paths)
    catalog_records = parse_search_protocol(paths.protocol_path)
    note_records = parse_notes_dir(paths.notes_dir)

    if not catalog_records and not bib_entries and not note_records:
        console.print(
            "[red]No bibliography, search catalog, or paper notes found.[/red] "
            "Run `refman init` to configure `refman.toml`."
        )
        raise typer.Exit(code=1)

    new_entries: list[LockEntry] = []
    seen_keys: set[str] = set()

    # 1. Optional Markdown catalog records (preserves curated filename mappings & scopes)
    for rec in catalog_records:
        bib = bib_entries.get(rec.citekey)
        note = note_records.get(rec.citekey)
        prev = existing_by_key.get(rec.citekey)

        doi = (
            (bib.doi if bib and bib.doi else None)
            or (note.doi if note and note.doi else None)
            or rec.doi
            or (prev.doi if prev else None)
        )
        title = (
            (bib.title if bib and bib.title else None)
            or (note.title if note and note.title else None)
            or rec.title_hint
        )
        year = (
            (bib.year if bib and bib.year else None)
            or (note.year if note and note.year else None)
            or (prev.year if prev else None)
        )

        local_file = paths.references_dir / rec.filename
        sha256: str | None = prev.sha256 if prev else None
        size_bytes: int | None = prev.size_bytes if prev else None
        if local_file.exists() and local_file.is_file():
            sha256 = compute_sha256(local_file)
            size_bytes = local_file.stat().st_size

        direct_url = (prev.sources.direct_url if prev else None) or (bib.url if bib else None)
        oa_url = prev.sources.oa_url if prev else None
        landing_url = (
            f"https://doi.org/{doi}"
            if doi
            else (
                rec.url
                or (note.url if note else None)
                or (prev.sources.landing_url if prev else None)
            )
        )

        new_entries.append(
            LockEntry(
                citekey=rec.citekey,
                scope=rec.scope,
                tier=rec.tier,
                title=title,
                year=year,
                doi=doi,
                filename=rec.filename,
                sha256=sha256,
                size_bytes=size_bytes,
                sources=SourceInfo(
                    direct_url=direct_url,
                    oa_url=oa_url,
                    landing_url=landing_url,
                ),
            )
        )
        seen_keys.add(rec.citekey)

    # 2. Reading-notes records not already listed in catalog
    note_only_keys: list[str] = []
    for citekey, note in note_records.items():
        if citekey in seen_keys:
            continue
        bib = bib_entries.get(citekey)
        prev = existing_by_key.get(citekey)
        filename = note.filename or (_resolve_bibtex_filename(bib, prev, paths) if bib else None)
        if not filename:
            console.print(
                f"[yellow]Warning:[/yellow] Note `{note.note_path.name}` has no PDF filename "
                f"metadata; skipping lock entry."
            )
            continue

        doi = (bib.doi if bib and bib.doi else None) or note.doi or (prev.doi if prev else None)
        title = (bib.title if bib and bib.title else None) or note.title or Path(filename).stem
        year = (
            (bib.year if bib and bib.year else None) or note.year or (prev.year if prev else None)
        )

        local_file = paths.references_dir / filename
        sha256 = prev.sha256 if prev else None
        size_bytes = prev.size_bytes if prev else None
        if local_file.exists() and local_file.is_file():
            sha256 = compute_sha256(local_file)
            size_bytes = local_file.stat().st_size

        direct_url = (prev.sources.direct_url if prev else None) or (bib.url if bib else None)
        oa_url = prev.sources.oa_url if prev else None
        landing_url = (
            f"https://doi.org/{doi}"
            if doi
            else (note.url or (prev.sources.landing_url if prev else None))
        )

        new_entries.append(
            LockEntry(
                citekey=citekey,
                scope="verified",
                tier="note-only" if not bib else "core",
                title=title,
                year=year,
                doi=doi,
                filename=filename,
                sha256=sha256,
                size_bytes=size_bytes,
                sources=SourceInfo(
                    direct_url=direct_url,
                    oa_url=oa_url,
                    landing_url=landing_url,
                ),
            )
        )
        seen_keys.add(citekey)
        if paths.protocol_path:
            note_only_keys.append(citekey)

    if note_only_keys:
        console.print(
            f"[yellow]Warning:[/yellow] Locked {len(note_only_keys)} paper(s) from notes "
            f"not yet listed in catalog: {', '.join(note_only_keys)}"
        )

    # 3. BibTeX-only entries (works out of the box when no catalog or notes exist)
    for citekey, bib in bib_entries.items():
        if citekey in seen_keys:
            continue
        prev = existing_by_key.get(citekey)
        filename = _resolve_bibtex_filename(bib, prev, paths)
        doi = bib.doi or (prev.doi if prev else None)

        local_file = paths.references_dir / filename
        sha256 = prev.sha256 if prev else None
        size_bytes = prev.size_bytes if prev else None
        if local_file.exists() and local_file.is_file():
            sha256 = compute_sha256(local_file)
            size_bytes = local_file.stat().st_size

        direct_url = (prev.sources.direct_url if prev else None) or bib.url
        oa_url = prev.sources.oa_url if prev else None
        landing_url = (
            f"https://doi.org/{doi}" if doi else (prev.sources.landing_url if prev else None)
        )

        new_entries.append(
            LockEntry(
                citekey=citekey,
                scope="verified",
                tier="bibtex",
                title=bib.title or Path(filename).stem,
                year=bib.year,
                doi=doi,
                filename=filename,
                sha256=sha256,
                size_bytes=size_bytes,
                sources=SourceInfo(
                    direct_url=direct_url,
                    oa_url=oa_url,
                    landing_url=landing_url,
                ),
            )
        )
        seen_keys.add(citekey)

    if resolve:
        targets = _filter_entries(new_entries, include_all=include_all)
        resolved_count = 0
        with build_http_client(config.email) as client:
            for entry in targets:
                if entry.sources.direct_url or entry.sources.oa_url:
                    resolved_count += 1
                    continue
                if not entry.doi:
                    continue
                console.print(f"Resolving [cyan]{entry.citekey}[/cyan] ({entry.doi})...", end=" ")
                res = resolve_oa_pdf_url(client, entry.doi, config.email)
                if res.url:
                    entry.sources.oa_url = res.url
                    resolved_count += 1
                    console.print(f"[green]OK[/green] ({res.provider})")
                else:
                    console.print(f"[yellow]none[/yellow] ({res.error})")
        console.print(
            f"Resolved OA/direct URLs for [bold]{resolved_count}/{len(targets)}[/bold] entries."
        )

    lockfile = Lockfile(entries=new_entries)
    save_lockfile(lockfile, paths.lockfile_path)

    verified_count = sum(1 for e in new_entries if e.scope == "verified")
    hashed_count = sum(1 for e in new_entries if e.sha256)
    console.print(
        f"[green]Wrote[/green] {paths.lockfile_path.name}: "
        f"[bold]{len(new_entries)}[/bold] total entries "
        f"([bold]{verified_count}[/bold] verified, [bold]{hashed_count}[/bold] hashed locally)."
    )


@app.command()
def status(
    include_all: Annotated[
        bool,
        typer.Option("--all", help="Include excluded and grey-literature entries."),
    ] = False,
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Repository root path (auto-detected if omitted)."),
    ] = None,
) -> None:
    """Compare references.lock.json against local files, BibTeX entries, and reading notes."""
    paths = _get_paths(root)
    lockfile = load_lockfile(paths.lockfile_path)
    if not lockfile:
        console.print(f"[red]{paths.lockfile_path.name} not found.[/red] Run `refman lock` first.")
        raise typer.Exit(code=1)

    entries = _filter_entries(lockfile.entries, include_all=include_all)
    table = Table(title="Reference Workspace Status")
    table.add_column("CiteKey", style="cyan", no_wrap=True)
    table.add_column("Scope", style="magenta")
    table.add_column("Source", style="blue")
    table.add_column("Status")
    table.add_column("Size", justify="right")

    counts = {"installed": 0, "modified": 0, "missing": 0}
    for entry in entries:
        local_file = paths.references_dir / entry.filename
        source_label = (
            "direct"
            if entry.sources.direct_url
            else ("oa" if entry.sources.oa_url else ("doi" if entry.doi else "manual"))
        )

        if not local_file.exists():
            counts["missing"] += 1
            table.add_row(entry.citekey, entry.scope, source_label, "[red]MISSING[/red]", "-")
        else:
            actual_size = local_file.stat().st_size
            if entry.sha256:
                actual_hash = compute_sha256(local_file)
                if actual_hash == entry.sha256:
                    counts["installed"] += 1
                    table.add_row(
                        entry.citekey,
                        entry.scope,
                        source_label,
                        "[green]INSTALLED[/green]",
                        _format_size(actual_size),
                    )
                else:
                    counts["modified"] += 1
                    table.add_row(
                        entry.citekey,
                        entry.scope,
                        source_label,
                        "[yellow]MODIFIED[/yellow]",
                        _format_size(actual_size),
                    )
            else:
                counts["installed"] += 1
                table.add_row(
                    entry.citekey,
                    entry.scope,
                    source_label,
                    "[green]PRESENT (unhashed)[/green]",
                    _format_size(actual_size),
                )

    console.print(table)
    console.print(
        f"Summary: [green]{counts['installed']} installed[/green], "
        f"[yellow]{counts['modified']} modified[/yellow], "
        f"[red]{counts['missing']} missing[/red]."
    )

    known_filenames = {e.filename for e in lockfile.entries}
    if paths.references_dir.exists():
        untracked = [
            f.name
            for f in sorted(paths.references_dir.iterdir())
            if f.is_file() and not f.name.endswith(".part") and f.name not in known_filenames
        ]
        if untracked:
            console.print(
                f"[yellow]Untracked files in {paths.references_dir.name}/ "
                f"({len(untracked)}):[/yellow]"
            )
            for name in untracked:
                console.print(f"  - {name}")

    bib_entries = parse_bibtex_files(paths.bib_paths)
    note_records = parse_notes_dir(paths.notes_dir)
    locked_keys = {e.citekey for e in lockfile.entries}

    unlinked_bib = [k for k in bib_entries if k not in locked_keys]
    if unlinked_bib:
        console.print(
            f"[yellow]BibTeX entries missing from lockfile ({len(unlinked_bib)}):[/yellow] "
            + ", ".join(unlinked_bib)
        )

    if paths.notes_dir and paths.notes_dir.exists():
        notes_missing_bib = [k for k in note_records if k not in bib_entries]
        if notes_missing_bib:
            console.print(
                f"[yellow]Notes missing from BibTeX ({len(notes_missing_bib)}):[/yellow] "
                + ", ".join(notes_missing_bib)
            )

        notes_missing_lock = [k for k in note_records if k not in locked_keys]
        if notes_missing_lock:
            console.print(
                f"[yellow]Notes missing from lockfile ({len(notes_missing_lock)}):[/yellow] "
                + ", ".join(notes_missing_lock)
            )

        bib_missing_notes = [k for k in bib_entries if k not in note_records]
        if bib_missing_notes:
            console.print(
                f"[yellow]BibTeX entries missing a reading note "
                f"({len(bib_missing_notes)}):[/yellow] " + ", ".join(bib_missing_notes)
            )


@app.command()
def install(
    include_all: Annotated[
        bool,
        typer.Option("--all", help="Also restore excluded and grey-literature entries."),
    ] = False,
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Install only specific citekey(s). Repeatable."),
    ] = None,
    no_oa: Annotated[
        bool,
        typer.Option("--no-oa", help="Skip Open Access HTTP downloads and use mirror only."),
    ] = False,
    mirror: Annotated[
        str | None,
        typer.Option("--mirror", help="Private mirror (local folder or rclone remote)."),
    ] = None,
    dest: Annotated[
        Path | None,
        typer.Option("--dest", help="Custom destination directory (overrides references_dir)."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show what would be installed without downloading files."),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help="Re-download even if the file already exists locally."),
    ] = False,
    strict_hash: Annotated[
        bool,
        typer.Option(
            "--strict-hash",
            help="Reject OA downloads whose SHA-256 differs from lockfile.",
        ),
    ] = False,
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Repository root path (auto-detected if omitted)."),
    ] = None,
) -> None:
    """Restore missing reference PDFs into references_dir from references.lock.json."""
    paths = _get_paths(root)
    config = load_config(paths)
    active_mirror = mirror or config.mirror
    dest_dir = dest.resolve() if dest else paths.references_dir

    lockfile = load_lockfile(paths.lockfile_path)
    if not lockfile:
        console.print(f"[red]{paths.lockfile_path.name} not found.[/red] Run `refman lock` first.")
        raise typer.Exit(code=1)

    targets = _filter_entries(lockfile.entries, include_all=include_all, only=only)
    if not targets:
        console.print("[yellow]No matching entries found in lockfile.[/yellow]")
        raise typer.Exit(code=0)

    cached = 0
    installed = 0
    manual_required: list[tuple[LockEntry, str]] = []

    with build_http_client(config.email) as client:
        for entry in targets:
            target_path = dest_dir / entry.filename
            expect_pdf = entry.filename.lower().endswith(".pdf")

            if target_path.exists() and not force:
                if not entry.sha256 or compute_sha256(target_path) == entry.sha256:
                    cached += 1
                    console.print(f"[dim]OK[/dim]       {entry.citekey} (cached)")
                    continue
                console.print(
                    f"[yellow]MODIFIED[/yellow] {entry.citekey} (local hash differs; pass --force)"
                )
                cached += 1
                continue

            if dry_run:
                plan_src = (
                    entry.sources.direct_url
                    or entry.sources.oa_url
                    or (
                        f"mirror:{active_mirror}"
                        if active_mirror
                        else f"doi:{entry.doi or 'manual'}"
                    )
                )
                console.print(f"[cyan]WOULD FETCH[/cyan] {entry.citekey} <- {plan_src}")
                continue

            success = False
            last_err = "no source available"

            if not no_oa:
                candidate_urls: list[tuple[str, str]] = []
                if entry.sources.direct_url:
                    candidate_urls.append(("direct", entry.sources.direct_url))
                if entry.sources.oa_url and entry.sources.oa_url != entry.sources.direct_url:
                    candidate_urls.append(("oa-cache", entry.sources.oa_url))

                for label, url in candidate_urls:
                    res = download_file(client, url, target_path, expect_pdf=expect_pdf)
                    if res.ok:
                        success = True
                        last_err = label
                        break
                    last_err = f"{label}: {res.error}"

                if not success and entry.doi:
                    seen_urls = {u for _, u in candidate_urls}
                    candidates = [
                        c
                        for c in resolve_oa_pdf_candidates(client, entry.doi, config.email)
                        if c.url and c.url not in seen_urls
                    ]
                    if not candidates and not candidate_urls:
                        last_err = "no legal OA PDF URL found"
                    for resolved in candidates:
                        if not resolved.url:
                            continue
                        res = download_file(
                            client, resolved.url, target_path, expect_pdf=expect_pdf
                        )
                        if res.ok:
                            success = True
                            last_err = f"oa-live:{resolved.provider}"
                            break
                        last_err = f"{resolved.provider}: {res.error}"

                if success and strict_hash and entry.sha256:
                    actual_hash = compute_sha256(target_path)
                    if actual_hash != entry.sha256:
                        target_path.unlink(missing_ok=True)
                        success = False
                        last_err = "strict-hash mismatch on OA download"

            if not success and active_mirror:
                m_res = fetch_from_mirror(entry, target_path, active_mirror)
                if m_res.ok:
                    success = True
                    last_err = "mirror"
                else:
                    last_err = f"{last_err}; mirror: {m_res.detail}"

            if success:
                installed += 1
                note = ""
                if entry.sha256 and compute_sha256(target_path) != entry.sha256:
                    note = " [yellow](hash differs from lock)[/yellow]"
                console.print(f"[green]INSTALLED[/green] {entry.citekey} ({last_err}){note}")
            else:
                manual_required.append((entry, last_err))
                console.print(f"[red]MANUAL[/red]    {entry.citekey} ({last_err})")

    if dry_run:
        return

    console.print(
        f"\nDone: [green]{installed} installed[/green], [dim]{cached} cached[/dim], "
        f"[red]{len(manual_required)} manual required[/red]."
    )

    if manual_required:
        console.print("\n[bold yellow]Manual Download Checklist:[/bold yellow]")
        for entry, reason in manual_required:
            link = entry.sources.landing_url or (
                f"https://doi.org/{entry.doi}" if entry.doi else "N/A"
            )
            console.print(f"  - [cyan]{entry.citekey}[/cyan] ({reason})")
            console.print(f"    URL : {link}")
            console.print(f"    Save: {dest_dir / entry.filename}")


@app.command()
def push(
    only_paywalled: Annotated[
        bool,
        typer.Option("--only-paywalled", help="Only upload entries without an OA or direct URL."),
    ] = False,
    include_all: Annotated[
        bool,
        typer.Option("--all", help="Include excluded and grey-literature entries."),
    ] = False,
    mirror: Annotated[
        str | None,
        typer.Option("--mirror", help="Target private mirror (local folder or rclone remote)."),
    ] = None,
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Repository root path (auto-detected if omitted)."),
    ] = None,
) -> None:
    """Back up local files from references_dir to your configured private mirror."""
    paths = _get_paths(root)
    config = load_config(paths)
    active_mirror = mirror or config.mirror

    if not active_mirror:
        console.print(
            "[red]No mirror configured.[/red] Pass `--mirror <path-or-rclone-remote>` "
            "or set `REFMAN_MIRROR` / `.refman.local.toml`."
        )
        raise typer.Exit(code=1)

    lockfile = load_lockfile(paths.lockfile_path)
    if not lockfile:
        console.print(f"[red]{paths.lockfile_path.name} not found.[/red] Run `refman lock` first.")
        raise typer.Exit(code=1)

    targets = _filter_entries(lockfile.entries, include_all=include_all)
    if only_paywalled:
        targets = [e for e in targets if not e.sources.direct_url and not e.sources.oa_url]

    pushed = 0
    skipped = 0
    failed = 0

    for entry in targets:
        src_path = paths.references_dir / entry.filename
        if not src_path.exists():
            skipped += 1
            console.print(f"[yellow]SKIP[/yellow]   {entry.citekey} (missing locally)")
            continue
        res = push_to_mirror(entry, src_path, active_mirror)
        if res.ok:
            pushed += 1
            console.print(f"[green]PUSHED[/green] {entry.citekey} -> {res.detail}")
        else:
            failed += 1
            console.print(f"[red]FAILED[/red] {entry.citekey} ({res.detail})")

    console.print(
        f"\nPush complete: [green]{pushed} pushed[/green], "
        f"[yellow]{skipped} skipped[/yellow], [red]{failed} failed[/red]."
    )
    if failed:
        raise typer.Exit(code=1)


@app.command("set-url")
def set_url(
    citekey: Annotated[str, typer.Argument(help="Citation key in references.lock.json.")],
    url: Annotated[str, typer.Argument(help="Direct PDF/file download URL.")],
    root: Annotated[
        Path | None,
        typer.Option("--root", help="Repository root path (auto-detected if omitted)."),
    ] = None,
) -> None:
    """Set a manual direct_url for a lockfile entry (useful for non-DOI papers)."""
    paths = _get_paths(root)
    lockfile = load_lockfile(paths.lockfile_path)
    if not lockfile:
        console.print(f"[red]{paths.lockfile_path.name} not found.[/red] Run `refman lock` first.")
        raise typer.Exit(code=1)

    entry = lockfile.by_citekey().get(citekey)
    if not entry:
        console.print(f"[red]CiteKey not found in lockfile:[/red] {citekey}")
        raise typer.Exit(code=1)

    entry.sources.direct_url = url.strip()
    save_lockfile(lockfile, paths.lockfile_path)
    console.print(f"[green]Updated[/green] direct_url for [cyan]{citekey}[/cyan].")


if __name__ == "__main__":
    app()
