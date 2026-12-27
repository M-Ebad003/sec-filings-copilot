"""Split a filing's Docling Markdown into retrieval-ready chunks.

Pure functions, no I/O, so every rule here can be unit-tested.
Pipeline: blocks (paragraphs / tables) -> drop junk -> clean tables -> track sections
and pages -> pack blocks into chunks of about TARGET_TOKENS without crossing a section.
"""

import re
from dataclasses import dataclass, field

TARGET_TOKENS = 500
# Rough English average. Gemini has no local tokenizer, and chunks stay far below
# its ~2,000-token input limit, so an estimate is enough for sizing.
CHARS_PER_TOKEN = 4
# Section labels longer than this are cut; real 10-K item titles fit comfortably.
MAX_SECTION_LABEL_CHARS = 120
# A real heading is a short line; longer lines that start with "Item" are prose.
MAX_HEADING_LINE_CHARS = 160
# A table listing this many items is the table of contents, not content.
MIN_TOC_ITEM_ROWS = 3

# "Item 1A. Risk Factors", "ITEM 1A.RISK FACTORS", "Item 1A" (number group, then title).
_ITEM = re.compile(r"^item\s+(\d{1,2}[a-c]?)\.?\s*(.*)$", re.IGNORECASE)
_PART = re.compile(r"^part\s+[ivx]+$", re.IGNORECASE)
# Page footers mark the END of a page: a bare "31" (Microsoft, NVIDIA, Amazon)
# or "Apple Inc. | 2024 Form 10-K | 31" (Apple). Alphabet's didn't survive conversion.
_PAGE_FOOTER = re.compile(r"^(?:.*form 10-k\s*\|\s*)?(\d{1,3})$", re.IGNORECASE)
_IMAGE = re.compile(r"^(?:<!--\s*image\s*-->|\S+\.(?:jpe?g|png|gif))$", re.IGNORECASE)
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    section: str | None
    # "21", or "21–22" when a chunk spans a page break; None when the filing has no footers.
    page: str | None
    text: str
    token_count: int


@dataclass(frozen=True)
class _Section:
    number: str  # "1A": compared to tell a new section from a repeated page header
    label: str


@dataclass
class _Piece:
    text: str
    page: int | None = None  # filled in when the footer that ends its page is reached


@dataclass
class _Group:
    section: _Section | None
    pieces: list[_Piece] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    return -(-len(text) // CHARS_PER_TOKEN)  # ceiling division


def split_blocks(markdown: str) -> list[tuple[bool, list[str]]]:
    """(is_table, lines) groups: tables are runs of `|` lines, paragraphs end at a blank line."""
    blocks: list[tuple[bool, list[str]]] = []
    current: list[str] = []
    current_is_table = False
    for raw in markdown.splitlines():
        line = raw.strip()
        is_table = line.startswith("|")
        if not line or (current and is_table != current_is_table):
            if current:
                blocks.append((current_is_table, current))
            current = []
        if line:
            current.append(line)
            current_is_table = is_table
    if current:
        blocks.append((current_is_table, current))
    return blocks


def clean_cells(row: str) -> list[str]:
    """Docling repeats merged cells and pads with empty ones; keep each value once."""
    cells: list[str] = []
    for cell in (cell.strip() for cell in row.strip().strip("|").split("|")):
        if not cell or (cells and cell == cells[-1]):
            continue
        if cell.startswith("%") and cells:
            cells[-1] += cell  # "2" "%" -> "2%"
        elif cells and cells[-1] == "$":
            cells[-1] = "$" + cell  # "$" "391,035" -> "$391,035"
        else:
            cells.append(cell)
    return cells


def _is_link_row(row: str) -> bool:
    # Rows with in-page links are navigation (table of contents, "back to top").
    return "](#" in row


def _clean_table(lines: list[str]) -> list[list[str]]:
    rows = [clean_cells(line) for line in lines if not _is_link_row(line)]
    return [
        row
        for row in rows
        if row and not all(_SEPARATOR_CELL.match(cell) for cell in row)
    ]


def _sentence_case(title: str) -> str:
    """ "RISK FACTORS" -> "Risk factors", leaving codes like "MD&A" and "10-K" as written."""
    words = [
        word.lower() if re.sub(r"[^\w&-]", "", word).isalpha() else word
        for word in title.split()
    ]
    sentence = " ".join(words)
    return sentence[:1].upper() + sentence[1:]


def _section_from_text(text: str) -> _Section | None:
    match = _ITEM.match(text.lstrip("#").strip())
    if not match:
        return None
    number, title = match.group(1).upper(), match.group(2).strip()
    if title.isupper():
        title = _sentence_case(title)
    label = f"Item {number}. {title}" if title else f"Item {number}"
    return _Section(number, label[:MAX_SECTION_LABEL_CHARS])


def _heading(
    is_table: bool, lines: list[str], rows: list[list[str]]
) -> _Section | None:
    if is_table:
        # Amazon writes headings as one-row tables: | Item 1A. | Risk Factors |
        return _section_from_text(" ".join(rows[0])) if len(rows) == 1 else None
    if len(lines) == 1 and len(lines[0]) <= MAX_HEADING_LINE_CHARS:
        return _section_from_text(lines[0])
    return None


def _is_toc_table(rows: list[list[str]]) -> bool:
    item_rows = sum(1 for row in rows if _ITEM.match(row[0]))
    return item_rows >= MIN_TOC_ITEM_ROWS


def _page_footer(lines: list[str]) -> int | None:
    match = _PAGE_FOOTER.match(lines[0]) if len(lines) == 1 else None
    return int(match.group(1)) if match else None


def _is_junk_text(lines: list[str]) -> bool:
    # Page headers ("PART II") and image placeholders repeat and answer nothing.
    return len(lines) == 1 and bool(_PART.match(lines[0]) or _IMAGE.match(lines[0]))


def _render_rows(rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


def _split_long_text(text: str, budget: int) -> list[str]:
    """Pack sentences up to the budget; cut a single over-long sentence by characters."""
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        candidate = f"{current} {sentence}".strip()
        if estimate_tokens(candidate) <= budget:
            current = candidate
            continue
        if current:
            pieces.append(current)
        max_chars = budget * CHARS_PER_TOKEN
        while estimate_tokens(sentence) > budget:
            pieces.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        current = sentence
    if current:
        pieces.append(current)
    return pieces


def _split_long_table(rows: list[list[str]], budget: int) -> list[str]:
    """Groups of rows that fit, each repeating the header row so numbers keep their labels."""
    header, body = rows[0], rows[1:]
    pieces: list[str] = []
    group: list[list[str]] = []
    for row in body:
        if group and estimate_tokens(_render_rows([header, *group, row])) > budget:
            pieces.append(_render_rows([header, *group]))
            group = []
        group.append(row)
    pieces.append(_render_rows([header, *group]))
    return pieces


def _pieces(
    is_table: bool, lines: list[str], rows: list[list[str]], budget: int
) -> list[str]:
    text = _render_rows(rows) if is_table else " ".join(lines)
    if estimate_tokens(text) <= budget:
        return [text]
    if is_table and len(rows) > 1:
        return _split_long_table(rows, budget)
    return _split_long_text(text, budget)


def _sections_with_pieces(markdown: str, budget: int) -> list[_Group]:
    """Content pieces grouped by the section they appear in, in document order."""
    groups = [_Group(None)]
    unpaged: list[
        _Piece
    ] = []  # pieces since the last footer: they're on the next page found
    last_page = 0
    for is_table, lines in split_blocks(markdown):
        footer = None if is_table else _page_footer(lines)
        if footer is not None:
            # Page numbers only go up; anything else is a stray number in the text.
            if footer > last_page:
                for piece in unpaged:
                    piece.page = footer
                unpaged, last_page = [], footer
            continue
        rows = _clean_table(lines) if is_table else []
        if (is_table and not rows) or (not is_table and _is_junk_text(lines)):
            continue
        if is_table and _is_toc_table(rows):
            continue
        section = _heading(is_table, lines, rows)
        if section:
            current = groups[-1].section
            if current and current.number == section.number:
                # Same item again (a page header, or "Item 1A" then "ITEM 1A. RISK FACTORS"):
                # keep the section, upgrading to the label with a title.
                if len(section.label) > len(current.label):
                    groups[-1].section = section
            else:
                groups.append(_Group(section))
            continue
        pieces = [_Piece(text) for text in _pieces(is_table, lines, rows, budget)]
        groups[-1].pieces.extend(pieces)
        unpaged.extend(pieces)
    return groups


def _page_label(pieces: list[_Piece]) -> str | None:
    pages = sorted({piece.page for piece in pieces if piece.page is not None})
    if not pages:
        return None
    return str(pages[0]) if len(pages) == 1 else f"{pages[0]}–{pages[-1]}"


def chunk_filing(
    markdown: str, header: str, target_tokens: int = TARGET_TOKENS
) -> list[Chunk]:
    """Chunks of about `target_tokens`, never crossing a section.

    `header` (e.g. "Apple Inc. · 10-K · Fiscal 2024") starts every chunk, plus the
    section, so each chunk says whose filing it is even when read on its own.
    """
    chunks: list[Chunk] = []

    def emit(section: _Section | None, body: list[_Piece]) -> None:
        title = f"{header} · {section.label}" if section else header
        text = f"{title}\n\n" + "\n\n".join(piece.text for piece in body)
        chunks.append(
            Chunk(
                index=len(chunks),
                section=section.label if section else None,
                page=_page_label(body),
                text=text,
                token_count=estimate_tokens(text),
            )
        )

    for group in _sections_with_pieces(markdown, target_tokens):
        body: list[_Piece] = []
        for piece in group.pieces:
            joined = "\n\n".join([*(p.text for p in body), piece.text])
            if body and estimate_tokens(joined) > target_tokens:
                emit(group.section, body)
                body = []
            body.append(piece)
        if body:
            emit(group.section, body)
    return chunks
