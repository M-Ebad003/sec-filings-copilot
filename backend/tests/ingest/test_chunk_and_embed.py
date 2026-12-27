from datetime import date

from ingest.chunk_and_embed import chunk_header, chunk_metadata


def test_chunk_header_names_company_form_and_year():
    assert (
        chunk_header("Apple Inc.", "AAPL", "10-K", 2024)
        == "Apple Inc. · 10-K · Fiscal 2024"
    )


def test_chunk_header_falls_back_to_ticker_without_a_company_name():
    assert chunk_header(None, "ZZZZ", "10-K", None) == "ZZZZ · 10-K"


def test_chunk_metadata_is_json_ready_for_filtering():
    metadata = chunk_metadata(
        ticker="AAPL",
        company_name="Apple Inc.",
        form="10-K",
        fiscal_year=2024,
        filing_date=date(2024, 11, 1),
    )

    assert metadata == {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "form": "10-K",
        "fiscal_year": 2024,
        "filing_date": "2024-11-01",
    }
