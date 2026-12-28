import pytest

from docx import Document

from app.services.document_processor import (
    DocumentProcessor,
    DocumentProcessingError,
)


@pytest.fixture
def processor():
    return DocumentProcessor()


def test_extract_txt(processor, tmp_path):
    file_path = tmp_path / "sample.txt"

    file_path.write_text(
        "Welcome     to NexaFlow.\n\n\n" "Our subscription costs $20.",
        encoding="utf-8",
    )

    result = processor.process_document(file_path)

    assert result["filename"] == "sample.txt"
    assert result["file_type"] == "txt"
    assert "Welcome to NexaFlow." in result["content"]
    assert "subscription costs $20." in result["content"]
    assert result["character_count"] > 0
    assert len(result["content_hash"]) == 64


def test_extract_docx(processor, tmp_path):
    file_path = tmp_path / "sample.docx"

    document = Document()
    document.add_paragraph("Welcome to NexaFlow.")

    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Starter"
    table.rows[0].cells[1].text = "$20"

    document.save(file_path)

    result = processor.process_document(file_path)

    assert "Welcome to NexaFlow." in result["content"]
    assert "Starter | $20" in result["content"]


def test_extract_pdf(processor, tmp_path, monkeypatch):
    import app.services.document_processor as module

    file_path = tmp_path / "sample.pdf"
    file_path.write_bytes(b"mock pdf")

    class FakePage:
        def extract_text(self):
            return "NexaFlow PDF support documentation."

    class FakePdfReader:
        def __init__(self, path):
            self.is_encrypted = False
            self.pages = [FakePage()]

    monkeypatch.setattr(
        module,
        "PdfReader",
        FakePdfReader,
    )

    result = processor.process_document(file_path)

    assert result["file_type"] == "pdf"
    assert "NexaFlow PDF" in result["content"]


def test_unsupported_file(processor, tmp_path):
    file_path = tmp_path / "sample.csv"
    file_path.write_text("name,value")

    with pytest.raises(DocumentProcessingError):
        processor.extract_text(file_path)


def test_missing_file(processor, tmp_path):
    file_path = tmp_path / "missing.txt"

    with pytest.raises(DocumentProcessingError):
        processor.extract_text(file_path)


def test_empty_document(processor, tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_text("   \n\n  ")

    with pytest.raises(DocumentProcessingError):
        processor.extract_text(file_path)


def test_hash_is_deterministic(processor):
    text = "NexaFlow customer support"

    first_hash = processor.calculate_hash(text)
    second_hash = processor.calculate_hash(text)

    assert first_hash == second_hash
