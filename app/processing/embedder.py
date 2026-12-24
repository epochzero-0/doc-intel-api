"""Blocks into passages, and passages into vectors."""
import re
from collections import Counter
from dataclasses import dataclass, replace

from app.openai_client import embed
from app.processing.parser import ABOVE, Block

PASSAGE = 1100  # characters of text a passage holds, its heading and lead-in not counted
BATCH = 64  # passages in one call
TITLE_BLOCKS = 100  # a heading over at least this many blocks, and most of the document, is its title


@dataclass
class Passage:
    content: str  # heading, lead-in, then the text: what is stored, embedded and shown to the model
    page_start: int | None = None
    page_end: int | None = None
    section: str | None = None


def chunk_text(text: str, size: int = PASSAGE) -> list[str]:
    """Whole sentences up to size. A sentence longer than that is cut between words, and a word between letters."""
    parts: list[str] = []
    for sentence in re.split(r"(?<=[.!?;:])\s+", text):
        while len(sentence) > size:
            cut = sentence.rfind(" ", size // 2, size)
            cut = cut if cut > 0 else size
            parts.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if parts and len(parts[-1]) + 1 + len(sentence) <= size:
            parts[-1] += " " + sentence
        elif sentence:
            parts.append(sentence)
    return parts


def make_passages(blocks: list[Block], size: int = PASSAGE) -> list[Passage]:
    """Neighbouring blocks under the same heading and lead-in share a passage while they fit."""
    blocks = without_title(blocks)
    out: list[Passage] = []
    open_key, used = None, 0
    for i, block in enumerate(blocks):
        after = blocks[i + 1] if i + 1 < len(blocks) else None
        if after and after.lead and after.section == block.section and after.lead.endswith(block.text):
            continue  # the next passage opens with it
        head = "\n".join(filter(None, [block.section, block.lead]))
        pieces = [block.text] if len(block.text) <= size else chunk_text(block.text, size)
        for n, piece in enumerate(pieces):
            if n and block.label:
                piece = f"{block.label} (continued): {piece}"
            key = (block.section, block.lead)
            if out and key == open_key and used + len(piece) < size:
                out[-1].content += "\n" + piece
                out[-1].page_end = block.page_end
                used += len(piece) + 1
            else:
                out.append(Passage("\n".join(filter(None, [head, piece])), block.page_start, block.page_end, block.section))
                open_key, used = key, len(piece)
    return out


def without_title(blocks: list[Block]) -> list[Block]:
    """In a long document the title is over every passage, so it tells none of them apart and makes all of them alike."""
    paths = [tuple(b.section.split(ABOVE)) if b.section else () for b in blocks]
    over = Counter(path[:n] for path in paths for n in range(1, len(path) + 1))
    titles = {path for path, count in over.items() if count >= TITLE_BLOCKS and count > len(blocks) / 2}
    return [replace(b, section=ABOVE.join(p for n, p in enumerate(path, 1) if path[:n] not in titles) or None)
            for b, path in zip(blocks, paths)]


def get_embeddings(texts: list[str]) -> list[list[float]]:
    return [vector for i in range(0, len(texts), BATCH)
            for vector in embed([t.replace("\n", " ") for t in texts[i:i + BATCH]])]


def get_embedding(text: str) -> list[float]:
    return get_embeddings([text])[0]
