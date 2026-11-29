#!/usr/bin/env python3
"""Conservative, deterministic light editing for generated YouTube transcripts.

Original transcript files are never modified. Only whitespace and spacing around
punctuation are normalized; words, word order, and punctuation marks are preserved.
"""
from __future__ import annotations

import csv
import json
import os
import re
import zipfile
from pathlib import Path

OUT = Path(os.environ.get("OUTPUT_DIR", "output"))
ORIGINALS = OUT / "transcripts"
EDITED = OUT / "edited_transcripts"

# Each rule is deliberately narrow. Every substitution is recorded in the change log.
RULES = [
    ("nonbreaking_space", "\u00a0", " ", "Replace non-breaking space with regular space"),
    ("tabs_to_spaces", r"\t+", " ", "Replace tabs with spaces"),
    ("multiple_spaces", r" {2,}", " ", "Collapse repeated horizontal spaces"),
    ("space_before_punctuation", r" +([,.;:!?…])", r"\1", "Remove space before punctuation"),
    ("space_after_opening_mark", r"([(\[{«]) +", r"\1", "Remove space after opening bracket/quote"),
    ("space_before_closing_mark", r" +([)\]}»])", r"\1", "Remove space before closing bracket/quote"),
    ("trailing_line_spaces", r"[ \t]+(?=\n|$)", "", "Remove trailing spaces at line ends"),
    ("excess_blank_lines", r"\n{3,}", "\n\n", "Limit blank lines to one"),
]


def visible(value: str) -> str:
    """Render whitespace visibly so CSV changes are understandable."""
    return value.replace("\\", "\\\\").replace("\t", "⇥").replace("\n", "↵").replace(" ", "␠").replace("\u00a0", "⍽")


def apply_rules(text: str, filename: str) -> tuple[str, list[dict]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    changes: list[dict] = []
    for rule_id, pattern, replacement, description in RULES:
        regex = re.compile(pattern)
        def replace(match, *, _rule=rule_id, _description=description, _replacement=replacement):
            before = match.group(0)
            after = match.expand(_replacement)
            if before != after:
                changes.append({
                    "file": filename,
                    "rule": _rule,
                    "description": _description,
                    "before": visible(before),
                    "after": visible(after),
                })
            return after
        text = regex.sub(replace, text)
    cleaned = text.strip()
    if cleaned != text:
        changes.append({
            "file": filename,
            "rule": "trim_outer_whitespace",
            "description": "Remove whitespace at the beginning/end of the file",
            "before": visible(text[:80]) + ("…" if len(text) > 80 else ""),
            "after": visible(cleaned[:80]) + ("…" if len(cleaned) > 80 else ""),
        })
    # A final newline is file formatting, not a change to spoken words.
    return cleaned + ("\n" if cleaned else ""), changes


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_current_rows() -> list[dict]:
    """Only rows in the current playlist manifest are eligible for output."""
    metadata_path = OUT / "metadata.json"
    if not metadata_path.is_file():
        raise RuntimeError("metadata.json is missing; refusing to package an unscoped transcript directory")
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    rows = payload.get("videos")
    if not isinstance(rows, list):
        raise RuntimeError("metadata.json does not contain a valid videos list")
    return rows


def build_combined_playlist(rows: list[dict]) -> list[Path]:
    """Combine only successful transcripts named by the current playlist manifest."""
    chunks, included = [], []
    for row in sorted(rows, key=lambda item: int(item.get("playlist_index") or 10**9)):
        if row.get("status") != "ok":
            continue
        filename = Path(row.get("transcript_file") or "").name
        if not filename:
            continue
        source = ORIGINALS / filename
        if not source.is_file() or source.stat().st_size == 0:
            continue
        title = (row.get("title") or source.stem).strip()
        url = (row.get("url") or "").strip()
        header = [f"ВИДЕО: {title}"]
        if url:
            header.append(f"ССЫЛКА: {url}")
        header.append("=" * 72)
        transcript = source.read_text(encoding="utf-8", errors="replace").strip("\ufeff\r\n")
        chunks.append("\n".join(header) + "\n\n" + transcript)
        included.append(source)
    (OUT / "playlist_transcripts.txt").write_text(
        ("\n\n\n".join(chunks) + "\n") if chunks else "Транскрипции пока не созданы.\n",
        encoding="utf-8",
    )
    print(f"Combined playlist TXT: {len(included)} transcript(s) in playlist order.")
    return included


def rebuild_zip(rows: list[dict], included: list[Path]) -> None:
    candidates = []
    for path in included:
        candidates.append((path, f"transcripts/{path.name}"))
        edited = EDITED / path.name
        if edited.is_file():
            candidates.append((edited, f"edited_transcripts/{edited.name}"))
    report_names = [
        "report.csv", "failed_videos.csv", "failed_videos.txt", "summary.json",
        "metadata.json", "manifest.json", "editorial_summary.csv",
        "editorial_changes.csv", "playlist_transcripts.txt",
    ]
    candidates.extend((OUT / name, name) for name in report_names if (OUT / name).is_file())
    with zipfile.ZipFile(OUT / "youtube-transcripts.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path, archive_name in candidates:
            archive.write(path, archive_name)


def main() -> int:
    if not ORIGINALS.exists():
        print(f"No original transcripts directory found: {ORIGINALS}")
        return 1
    try:
        rows = load_current_rows()
    except Exception as exc:
        print(f"Refusing unscoped editorial processing: {exc}")
        return 2
    EDITED.mkdir(parents=True, exist_ok=True)
    summary_rows: list[dict] = []
    change_rows: list[dict] = []
    included = []

    for row in sorted(rows, key=lambda item: int(item.get("playlist_index") or 10**9)):
        if row.get("status") != "ok":
            continue
        filename = Path(row.get("transcript_file") or "").name
        if not filename:
            continue
        source = ORIGINALS / filename
        if not source.is_file() or source.stat().st_size == 0:
            continue
        included.append(source)
        original = source.read_text(encoding="utf-8", errors="replace")
def main() -> int:
    if not ORIGINALS.exists():
        print(f"No original transcripts directory found: {ORIGINALS}")
        return 1
    EDITED.mkdir(parents=True, exist_ok=True)
    summary_rows: list[dict] = []
    change_rows: list[dict] = []

    for source in sorted(ORIGINALS.glob("*.txt")):
        original = source.read_text(encoding="utf-8", errors="replace")
        edited, changes = apply_rules(original, source.name)
        destination = EDITED / source.name
        destination.write_text(edited, encoding="utf-8")
        summary_rows.append({
            "file": source.name,
            "edited_file": str(destination),
            "status": "changed" if changes else "unchanged",
            "change_count": len(changes),
            "original_characters": len(original),
            "edited_characters": len(edited.rstrip("\n")),
            "editing_scope": "whitespace and punctuation spacing only",
        })
        for change in changes:
            change_rows.append({
                **change,
                "edited_file": str(destination),
            })

    write_csv(
        OUT / "editorial_summary.csv",
        summary_rows,
        ["file", "edited_file", "status", "change_count", "original_characters",
         "edited_characters", "editing_scope"],
    )
    write_csv(
        OUT / "editorial_changes.csv",
        change_rows,
        ["file", "edited_file", "rule", "description", "before", "after"],
    )
    combined_sources = build_combined_playlist(rows)
    rebuild_zip(rows, combined_sources)
    print(
        f"Light editing complete: {len(summary_rows)} files; "
        f"{sum(row['change_count'] for row in summary_rows)} formatting changes. "
        "Original transcripts were not modified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
