# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- `markdown/` holds the same filings converted to Markdown by Docling, same year layout plus its own `manifest.json`.
- Downloaded and converted payloads are gitignored because the corpus can get large.
- Fetch a sample corpus with `uv run data/download.py`
- Convert the HTML filings to Markdown with `uv run data/convert_to_markdown.py` (first run downloads Docling and its models, which is large and slow)
