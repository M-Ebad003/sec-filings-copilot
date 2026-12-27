# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "docling==2.158.0",
# ]
#
# [tool.uv]
# # Same supply-chain rule as the backend: ignore anything published in the last week.
# exclude-newer = "7 days"
# ///
from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from docling.document_converter import DocumentConverter

# Params: edit these, then run `uv run data/convert_to_markdown.py`
INPUT_DIR = Path(__file__).resolve().parent / "downloads"
OUTPUT_DIR = Path(__file__).resolve().parent / "markdown"
CLEAR_OUTPUT_DIR = False
SKIP_EXISTING = True


def load_download_manifest() -> dict:
    manifest_path = INPUT_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing {manifest_path}. Run `uv run data/download.py` first."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest.get("filings"):
        raise ValueError(f"No filings listed in {manifest_path}")
    return manifest


def convert_downloads_to_markdown() -> dict:
    source_manifest = load_download_manifest()

    if CLEAR_OUTPUT_DIR and OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Docling keeps headings and tables, which matter for sections and financial figures.
    converter = DocumentConverter()
    manifest = {
        "source": source_manifest.get("source", "SEC EDGAR"),
        "converted_at_utc": datetime.now(UTC).isoformat(),
        "form": source_manifest.get("form", "10-K"),
        "converted_count": 0,
        "skipped_count": 0,
        "filings": [],
    }

    for filing in source_manifest["filings"]:
        html_relative = filing["local_path"]
        html_path = INPUT_DIR / html_relative
        if not html_path.is_file():
            raise FileNotFoundError(f"Missing HTML file: {html_path}")

        md_relative = str(Path(html_relative).with_suffix(".md"))
        md_path = OUTPUT_DIR / md_relative
        md_path.parent.mkdir(parents=True, exist_ok=True)

        if SKIP_EXISTING and md_path.exists():
            print(f"Skipping existing {md_relative}")
            manifest["skipped_count"] += 1
        else:
            print(f"Converting {html_relative}...")
            result = converter.convert(html_path)
            md_path.write_text(result.document.export_to_markdown(), encoding="utf-8")
            manifest["converted_count"] += 1

        # Same entry as the download manifest, pointing at the Markdown file instead.
        manifest["filings"].append(
            {**filing, "html_local_path": html_relative, "local_path": md_relative}
        )

    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    result = convert_downloads_to_markdown()
    print(
        f"Converted {result['converted_count']}, skipped {result['skipped_count']} "
        f"filing(s) from {INPUT_DIR} to {OUTPUT_DIR}"
    )
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
