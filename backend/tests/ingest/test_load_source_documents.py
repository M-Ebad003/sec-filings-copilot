import json
from datetime import date

import pytest

from ingest.load_source_documents import document_fields, new_filings, read_manifest

NVIDIA_FILING = {
    "ticker": "NVDA",
    "cik": "0001045810",
    "form": "10-K",
    "filing_date": "2025-02-26",
    "report_date": "2025-01-26",
    "accession_number": "0001045810-25-000023",
    "primary_document": "nvda-20250126.htm",
    "source_url": "https://www.sec.gov/Archives/edgar/data/1045810/x/nvda-20250126.htm",
    "local_path": "2025/nvda.md",
}


def write_markdown(tmp_path, text="# NVIDIA 10-K"):
    path = tmp_path / NVIDIA_FILING["local_path"]
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")


def test_document_fields_maps_a_manifest_entry(tmp_path):
    write_markdown(tmp_path, "Item 1A. Risk Factors")

    fields = document_fields(NVIDIA_FILING, tmp_path)

    assert fields["company_name"] == "NVIDIA Corporation"
    assert fields["filing_date"] == date(2025, 2, 26)
    assert fields["report_date"] == date(2025, 1, 26)
    # NVIDIA's year ending January 2025 is its fiscal 2025.
    assert fields["fiscal_year"] == 2025
    assert fields["markdown_content"] == "Item 1A. Risk Factors"
    assert fields["ingested_at"] is None


def test_unknown_ticker_gets_no_company_name(tmp_path):
    write_markdown(tmp_path)

    fields = document_fields({**NVIDIA_FILING, "ticker": "ZZZZ"}, tmp_path)

    assert fields["company_name"] is None


def test_new_filings_skips_ones_already_loaded():
    other = {**NVIDIA_FILING, "accession_number": "0000320193-24-000123"}

    result = new_filings([NVIDIA_FILING, other], {NVIDIA_FILING["accession_number"]})

    assert result == [other]


def test_read_manifest_explains_a_missing_conversion(tmp_path):
    with pytest.raises(FileNotFoundError, match="convert_to_markdown"):
        read_manifest(tmp_path)


def test_read_manifest_rejects_an_empty_list(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"filings": []}))

    with pytest.raises(ValueError, match="No filings"):
        read_manifest(tmp_path)
