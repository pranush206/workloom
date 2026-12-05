"""Layout-aware chunking, in the spirit of RAGFlow's "General" parser: split on paragraph/heading
boundaries first, then fall back to a sliding window over raw characters for paragraphs that are
still too long. See docs/adr/001-retrieval-pipeline.md.
"""

import re
from dataclasses import dataclass

MAX_CHUNK_CHARS = 1200
OVERLAP_CHARS = 150
MIN_CHUNK_CHARS = 40

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass
class Chunk:
    content: str
    char_start: int
    char_end: int
    heading_path: str | None


def chunk_text(text: str) -> list[Chunk]:
    paragraphs = _split_paragraphs(text)
    chunks: list[Chunk] = []
    heading_stack: list[tuple[int, str]] = []  # (level, text)

    buffer = ""
    buffer_start = 0

    def flush():
        nonlocal buffer, buffer_start
        content = buffer.strip()
        if len(content) >= MIN_CHUNK_CHARS:
            heading_path = " > ".join(h for _, h in heading_stack) or None
            start = buffer_start + (len(buffer) - len(buffer.lstrip()))
            chunks.append(Chunk(content=content, char_start=start, char_end=start + len(content), heading_path=heading_path))
        buffer = ""

    for para, para_start in paragraphs:
        heading_match = _HEADING_RE.match(para.strip())
        if heading_match:
            flush()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            heading_stack = [h for h in heading_stack if h[0] < level]
            heading_stack.append((level, title))
            buffer_start = para_start
            continue

        candidate = f"{buffer}\n\n{para}" if buffer else para
        if len(candidate) <= MAX_CHUNK_CHARS:
            if not buffer:
                buffer_start = para_start
            buffer = candidate
            continue

        flush()
        if len(para) > MAX_CHUNK_CHARS:
            chunks.extend(_sliding_window(para, para_start, heading_stack))
            buffer_start = para_start + len(para)
        else:
            buffer = para
            buffer_start = para_start

    flush()
    return chunks


def _split_paragraphs(text: str) -> list[tuple[str, int]]:
    paragraphs = []
    pos = 0
    for block in re.split(r"\n\s*\n", text):
        start = text.index(block, pos) if block else pos
        if block.strip():
            paragraphs.append((block, start))
        pos = start + len(block)
    return paragraphs


def _sliding_window(text: str, offset: int, heading_stack: list[tuple[int, str]]) -> list[Chunk]:
    heading_path = " > ".join(h for _, h in heading_stack) or None
    windows = []
    start = 0
    while start < len(text):
        end = min(start + MAX_CHUNK_CHARS, len(text))
        content = text[start:end].strip()
        if len(content) >= MIN_CHUNK_CHARS:
            windows.append(
                Chunk(content=content, char_start=offset + start, char_end=offset + end, heading_path=heading_path)
            )
        if end == len(text):
            break
        start = end - OVERLAP_CHARS
    return windows
