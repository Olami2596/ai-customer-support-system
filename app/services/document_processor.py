import hashlib
import re
import unicodedata

from pathlib import Path

from docx import Document
from pypdf import PdfReader


class DocumentProcessingError(Exception):
    """Raised when a document cannot be processed."""


class DocumentProcessor:
    """Extracts and cleans text from supported documents."""

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}

    def extract_text(self, file_path: str | Path) -> str:
        """Extract text based on the document's extension."""

        path = Path(file_path)

        if not path.exists():
            raise DocumentProcessingError(f"Document not found: {path}")

        if not path.is_file():
            raise DocumentProcessingError(f"Path is not a file: {path}")

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_EXTENSIONS:
            raise DocumentProcessingError(f"Unsupported document format: {extension}")

        try:
            if extension == ".pdf":
                text = self._extract_pdf(path)

            elif extension == ".docx":
                text = self._extract_docx(path)

            else:
                text = self._extract_txt(path)

        except DocumentProcessingError:
            raise

        except Exception as exc:
            raise DocumentProcessingError(
                f"Failed to process {path.name}: {exc}"
            ) from exc

        cleaned_text = self.clean_text(text)

        if not cleaned_text:
            raise DocumentProcessingError(f"No readable text found in {path.name}")

        return cleaned_text

    def _extract_pdf(self, path: Path) -> str:
        """Extract text from PDF pages."""

        reader = PdfReader(str(path))

        if reader.is_encrypted:
            raise DocumentProcessingError("Encrypted PDFs are not currently supported.")

        pages = []

        for page in reader.pages:
            page_text = page.extract_text()

            if page_text:
                pages.append(page_text)

        return "\n\n".join(pages)

    def _extract_docx(self, path: Path) -> str:
        """Extract text from Word paragraphs and tables."""

        document = Document(str(path))

        sections = []

        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                sections.append(paragraph.text)

        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]

                sections.append(" | ".join(cells))

        return "\n\n".join(sections)

    def _extract_txt(self, path: Path) -> str:
        """Read plain text files."""

        return path.read_text(encoding="utf-8-sig")

    @staticmethod
    def clean_text(text: str) -> str:
        """Normalize extracted text without losing meaning."""

        text = unicodedata.normalize("NFKC", text)

        text = text.replace("\xa0", " ")
        text = text.replace("\r\n", "\n")
        text = text.replace("\r", "\n")

        # Normalize spaces and tabs within each line.
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]

        # Remove excessive blank lines.
        cleaned = "\n".join(lines)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)

        return cleaned.strip()

    @staticmethod
    def calculate_hash(text: str) -> str:
        """Generate a SHA-256 fingerprint of document text."""

        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def process_document(self, file_path: str | Path) -> dict:
        """Extract, clean and return document information."""

        path = Path(file_path)

        text = self.extract_text(path)

        return {
            "filename": path.name,
            "file_type": path.suffix.lower().lstrip("."),
            "content": text,
            "character_count": len(text),
            "content_hash": self.calculate_hash(text),
        }
