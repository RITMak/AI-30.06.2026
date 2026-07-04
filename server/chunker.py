"""
Chunker: FixedSizeChunker + StructureChunker
Fixed-size: reshet text na chunki po N slov s overlap-om
Structure: po zagolovkam/markdown, stranicam PDF, abzacam TXT
"""
import re


class Chunk:
    def __init__(self, chunk_id, text, strategy, source, section,
                 char_start=0, char_end=0, token_count=0):
        self.chunk_id = chunk_id
        self.text = text
        self.strategy = strategy
        self.source = source
        self.section = section
        self.char_start = char_start
        self.char_end = char_end
        self.token_count = token_count

    def to_dict(self):
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "strategy": self.strategy,
            "source": self.source,
            "section": self.section,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "token_count": self.token_count,
        }


class FixedSizeChunker:
    def __init__(self, chunk_size=512, overlap=50):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk(self, text, source="unknown"):
        words = text.split()
        chunks = []
        step = self.chunk_size - self.overlap
        total = len(words)
        idx = 0
        n = 0
        while idx < total:
            end = min(idx + self.chunk_size, total)
            chunk_text = " ".join(words[idx:end])
            n += 1
            chunks.append(Chunk(
                chunk_id=n,
                text=chunk_text,
                strategy="fixed_size",
                source=source,
                section=f"chunk {n}",
                char_start=len(" ".join(words[:idx])),
                char_end=len(" ".join(words[:end])),
                token_count=end - idx,
            ))
            if end == total:
                break
            idx += step
        return [c.to_dict() for c in chunks]


class StructureChunker:
    def chunk(self, text, source="unknown", file_ext=""):
        ext = file_ext.lower()
        if ext == ".md" or ext == ".markdown":
            return self._chunk_markdown(text, source)
        elif ext == ".pdf":
            return self._chunk_pdf_by_page(text, source)
        else:
            return self._chunk_by_paragraphs(text, source)

    def _chunk_markdown(self, text, source):
        chunks = []
        # Regex dlya zagolovkov ## ili ###
        pattern = r"^(#{2,3})\s+(.+)$"
        lines = text.split("\n")
        current_section = "intro"
        current_lines = []
        n = 0

        for line in lines:
            m = re.match(pattern, line.strip())
            if m:
                if current_lines:
                    n += 1
                    chunk_text = "\n".join(current_lines).strip()
                    if chunk_text:
                        chunks.append(Chunk(
                            chunk_id=n, text=chunk_text,
                            strategy="structure", source=source,
                            section=current_section,
                            token_count=len(chunk_text.split()),
                        ).to_dict())
                current_section = m.group(2).strip()
                current_lines = [line]
            else:
                current_lines.append(line)

        if current_lines:
            n += 1
            chunk_text = "\n".join(current_lines).strip()
            if chunk_text:
                chunks.append(Chunk(
                    chunk_id=n, text=chunk_text,
                    strategy="structure", source=source,
                    section=current_section,
                    token_count=len(chunk_text.split()),
                ).to_dict())
        return chunks

    def _chunk_pdf_by_page(self, text, source):
        """PDF text uzhe razbit po stranicam s pomoshyu pymupdf.
        Kazhdaya stranica = otdelny chank."""
        chunks = []
        pages = text.split("\f")  # form feed = razdelitel stranic
        for i, page_text in enumerate(pages):
            page_text = page_text.strip()
            if not page_text:
                continue
            chunks.append(Chunk(
                chunk_id=i + 1,
                text=page_text,
                strategy="structure",
                source=source,
                section=f"Страница {i + 1}",
                token_count=len(page_text.split()),
            ).to_dict())
        return chunks

    def _chunk_by_paragraphs(self, text, source):
        """Dlya TXT: rezhem po pustym strokam, obedinyaem melkie."""
        paragraphs = re.split(r"\n\s*\n", text)
        chunks = []
        n = 0
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            n += 1
            chunks.append(Chunk(
                chunk_id=n,
                text=para,
                strategy="structure",
                source=source,
                section=f"Абзац {n}",
                token_count=len(para.split()),
            ).to_dict())
        return chunks