import hashlib
import re

from app.schemas.document import DocumentChunk

SECTION_PATTERN = re.compile(r"^\s*(\d+)\.\s+(.+?)\s*$")

QUESTION_PATTERN = re.compile(r"^\s*(\d+\.\d+)\s+(.+?)\s*$")


class ChunkingService:
    def __init__(self, max_words: int = 140, overlap_words: int = 20):
        if max_words <= overlap_words:
            raise ValueError("max_words must be greater than overlap_words")

        self.max_words = max_words
        self.overlap_words = overlap_words

    def _split_words(self, text: str) -> list[str]:
        words = text.split()

        if len(words) <= self.max_words:
            return [text.strip()]

        chunks = []
        step = self.max_words - self.overlap_words

        for start in range(0, len(words), step):
            part = words[start : start + self.max_words]

            if not part:
                break

            chunks.append(" ".join(part))

            if start + self.max_words >= len(words):
                break

        return chunks

    def _make_chunk_id(
        self,
        document_hash: str,
        section_title: str,
        question_id: str | None,
        chunk_index: int,
        text: str,
    ) -> str:
        identity = (
            f"{document_hash}|{section_title}|"
            f"{question_id or ''}|{chunk_index}|{text}"
        )

        return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]

    def _build_chunk(
        self,
        item: dict,
        text: str,
        filename: str,
        document_hash: str,
        chunk_index: int,
    ) -> DocumentChunk:

        return DocumentChunk(
            chunk_id=self._make_chunk_id(
                document_hash,
                item["section_title"],
                item["question_id"],
                chunk_index,
                text,
            ),
            text=text,
            source_filename=filename,
            document_hash=document_hash,
            section_title=item["section_title"],
            question_id=item["question_id"],
            chunk_index=chunk_index,
        )

    def chunk_document(
        self,
        processed_document: dict,
    ) -> list[DocumentChunk]:

        content = processed_document["content"]
        filename = processed_document["filename"]
        document_hash = processed_document["content_hash"]

        sections = []

        current_section = "Document Overview"
        current_question_id = None
        current_question = None
        current_lines = []

        def flush_item():
            nonlocal current_lines

            text = "\n".join(current_lines).strip()

            if text:
                sections.append(
                    {
                        "section_title": current_section,
                        "question_id": current_question_id,
                        "question": current_question,
                        "text": text,
                    }
                )

            current_lines = []

        for line in content.splitlines():
            stripped = line.strip()

            if not stripped or re.fullmatch(r"=+", stripped):
                continue

            # Check FAQ questions before numbered section headings.
            question_match = QUESTION_PATTERN.match(stripped)

            if question_match:
                flush_item()

                current_question_id = question_match.group(1)
                current_question = question_match.group(2)

                current_lines = [f"{current_question_id} {current_question}"]
                continue

            # Supports both uppercase and mixed-case section headings.
            section_match = SECTION_PATTERN.match(stripped)

            if section_match:
                flush_item()

                current_section = section_match.group(2).strip().title()
                current_question_id = None
                current_question = None
                continue

            current_lines.append(stripped)

        flush_item()

        chunks = []
        chunk_index = 0

        for item in sections:
            question = item["question"]
            text = item["text"]

            if question:
                question_prefix = f"{item['question_id']} {question}"

                answer = text[len(question_prefix) :].strip()

                answer_parts = self._split_words(answer) if answer else [""]

                for answer_part in answer_parts:
                    chunk_text = question_prefix

                    if answer_part:
                        chunk_text += f"\n{answer_part}"

                    chunks.append(
                        self._build_chunk(
                            item,
                            chunk_text,
                            filename,
                            document_hash,
                            chunk_index,
                        )
                    )

                    chunk_index += 1

            else:
                for part in self._split_words(text):
                    chunks.append(
                        self._build_chunk(
                            item,
                            part,
                            filename,
                            document_hash,
                            chunk_index,
                        )
                    )

                    chunk_index += 1

        return chunks
