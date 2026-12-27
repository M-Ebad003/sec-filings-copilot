import pytest

from ingest.chunking import CHARS_PER_TOKEN, chunk_filing, clean_cells, split_blocks

HEADER = "Apple Inc. · 10-K · Fiscal 2024"


def sections(markdown: str) -> list[str | None]:
    return [chunk.section for chunk in chunk_filing(markdown, HEADER)]


def test_split_blocks_separates_paragraphs_and_tables():
    markdown = (
        "First paragraph.\n\nSecond paragraph.\n| a | b |\n| c | d |\nAfter table."
    )

    assert split_blocks(markdown) == [
        (False, ["First paragraph."]),
        (False, ["Second paragraph."]),
        (True, ["| a | b |", "| c | d |"]),
        (False, ["After table."]),
    ]


def test_clean_cells_removes_docling_repeats_and_joins_symbols():
    row = "| Total net sales | Total net sales |  | $ | 391,035 | | 2 | 2 | % |"

    assert clean_cells(row) == ["Total net sales", "$391,035", "2%"]


@pytest.mark.parametrize(
    ("heading", "label"),
    [
        ("Item 1A. Risk Factors", "Item 1A. Risk Factors"),  # Apple, NVIDIA
        ("ITEM 1A. RISK FACTORS", "Item 1A. Risk factors"),  # Microsoft
        ("ITEM 1A.RISK FACTORS", "Item 1A. Risk factors"),  # Alphabet: no space
        (
            "| Item 1A. | Item 1A. | Risk Factors | Risk Factors |",
            "Item 1A. Risk Factors",
        ),  # Amazon
        ("ITEM 16. FORM 10-K SUMMARY", "Item 16. Form 10-K summary"),
        ("ITEM 7. MD&A", "Item 7. MD&A"),
        (
            "ITEM 5. MARKET FOR REGISTRANT'S EQUITY, AND MATTERS",
            "Item 5. Market for registrant's equity, and matters",
        ),
    ],
)
def test_section_headings_in_every_company_style(heading, label):
    assert sections(f"{heading}\n\nWe face risks.") == [label]


def test_text_before_the_first_item_has_no_section():
    assert sections("Cover page text.\n\nItem 1. Business\n\nWe make phones.") == [
        None,
        "Item 1. Business",
    ]


def test_a_mention_of_an_item_inside_prose_is_not_a_heading():
    prose = "Item 1A of this report describes risks " + "in detail " * 20 + "."

    assert sections(f"Item 1. Business\n\n{prose}") == ["Item 1. Business"]


def test_repeated_item_heading_keeps_one_section_with_the_fuller_label():
    markdown = (
        "Item 1A\n\nITEM 1A. RISK FACTORS\n\nFirst risk.\n\nItem 1A\n\nSecond risk."
    )

    chunks = chunk_filing(markdown, HEADER)

    assert [chunk.section for chunk in chunks] == ["Item 1A. Risk factors"]
    assert "First risk." in chunks[0].text and "Second risk." in chunks[0].text


def test_chunks_never_cross_a_section():
    markdown = "Item 1. Business\n\nShort.\n\nItem 2. Properties\n\nAlso short."

    chunks = chunk_filing(markdown, HEADER)

    assert [chunk.section for chunk in chunks] == [
        "Item 1. Business",
        "Item 2. Properties",
    ]
    assert "Also short." not in chunks[0].text


def test_every_chunk_starts_with_the_filing_and_section():
    chunk = chunk_filing("Item 7. MD&A\n\nNet sales grew.", HEADER)[0]

    assert chunk.text == f"{HEADER} · Item 7. MD&A\n\nNet sales grew."
    assert chunk.index == 0


def test_junk_is_dropped():
    markdown = (
        "Item 1. Business\n\nPART I\n\n<!-- image -->\n\nlogo.jpg\n\n"
        "| [Table of Contents](#top) | Apple Inc. |\n\nReal content."
    )

    text = chunk_filing(markdown, HEADER)[0].text

    assert text.endswith("Item 1. Business\n\nReal content.")


def test_table_of_contents_table_is_dropped():
    toc = (
        "| Item 1. | Business |\n| Item 1A. | Risk Factors |\n| Item 2. | Properties |"
    )

    assert sections(f"{toc}\n\nItem 1. Business\n\nContent.") == ["Item 1. Business"]


def test_blocks_are_packed_up_to_the_target_size():
    paragraphs = "\n\n".join(f"Paragraph {n} " + "word " * 30 for n in range(10))

    chunks = chunk_filing(
        f"Item 1. Business\n\n{paragraphs}", HEADER, target_tokens=120
    )

    assert len(chunks) > 1
    assert all(
        chunk.token_count <= 120 + 20 for chunk in chunks
    )  # header adds a little


def test_long_table_is_split_with_its_header_row_repeated():
    rows = "\n".join(f"| Region {n} | {n},000 |" for n in range(60))
    table = f"| Region | 2024 |\n{rows}"

    chunks = chunk_filing(f"Item 7. MD&A\n\n{table}", HEADER, target_tokens=100)

    assert len(chunks) > 1
    assert all("| Region | 2024 |" in chunk.text for chunk in chunks)


def test_long_paragraph_is_split_at_sentence_ends():
    sentences = " ".join(f"Sentence number {n} ends here." for n in range(100))

    chunks = chunk_filing(f"Item 1. Business\n\n{sentences}", HEADER, target_tokens=80)

    assert len(chunks) > 1
    assert all(chunk.text.endswith("ends here.") for chunk in chunks)


def test_one_over_long_sentence_is_cut_to_fit():
    sentence = "x" * (300 * CHARS_PER_TOKEN)

    chunks = chunk_filing(f"Item 1. Business\n\n{sentence}", HEADER, target_tokens=100)

    assert len(chunks) == 3


class TestPages:
    def test_footer_numbers_the_page_that_just_ended(self):
        markdown = "Item 1. Business\n\nOn page one.\n\n1\n\nOn page two.\n\n2"

        chunks = chunk_filing(markdown, HEADER, target_tokens=4)

        assert [(chunk.page, chunk.text.split("\n\n")[-1]) for chunk in chunks] == [
            ("1", "On page one."),
            ("2", "On page two."),
        ]

    def test_apple_style_footer(self):
        markdown = "Item 1. Business\n\nText.\n\nApple Inc. | 2024 Form 10-K | 31"

        assert chunk_filing(markdown, HEADER)[0].page == "31"

    def test_chunk_spanning_a_page_break_gets_a_range(self):
        markdown = "Item 1. Business\n\nEnd of page.\n\n4\n\nStart of next.\n\n5"

        assert chunk_filing(markdown, HEADER)[0].page == "4–5"

    def test_a_number_that_goes_down_is_not_a_page(self):
        markdown = "Item 1. Business\n\nText.\n\n12\n\nMore text.\n\n3\n\nLast.\n\n13"

        assert chunk_filing(markdown, HEADER)[0].page == "12–13"

    def test_no_footers_means_no_page(self):
        assert chunk_filing("Item 1. Business\n\nText.", HEADER)[0].page is None
