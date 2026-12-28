from pydantic import BaseModel, Field

class DocumentChunk(BaseModel):
    chunk_id: str
    text: str

    source_filename: str
    document_hash: str

    section_title: str
    question_id: str | None = None
    chunk_index: int = Field(ge=0)
