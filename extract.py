import io
import os
from typing import Literal

from pypdf import PdfReader
from pptx import Presentation


SUPPORTED_EXTENSIONS = (".pdf", ".pptx")


def detect_file_type(filename: str) -> Literal["pdf", "pptx"]:
    """
    Infer file type from the filename extension.
    """
    _, ext = os.path.splitext(filename.lower())
    if ext == ".pdf":
        return "pdf"
    if ext == ".pptx":
        return "pptx"
    raise ValueError(f"Unsupported file type '{ext}'. Only .pdf and .pptx are supported for now.")


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Simple text extraction from a PDF using pypdf.
    No OCR – this will not work well on scanned/image-only decks.
    """
    reader = PdfReader(io.BytesIO(file_bytes))
    chunks = []

    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as e:
            text = ""
        text = text.strip()
        if text:
            chunks.append(f"--- Page {i} ---\n{text}")

    combined = "\n\n".join(chunks).strip()
    return combined


def extract_text_from_pptx(file_bytes: bytes) -> str:
    """
    Extract text from a PPTX file using python-pptx.
    We grab text from all shapes on each slide.
    """
    prs = Presentation(io.BytesIO(file_bytes))
    slide_texts = []

    for i, slide in enumerate(prs.slides, start=1):
        slide_chunks = []

        for shape in slide.shapes:
            # Many shapes have .text; we just collect it if present
            if hasattr(shape, "text"):
                txt = (shape.text or "").strip()
                if txt:
                    slide_chunks.append(txt)

        if slide_chunks:
            slide_texts.append(f"--- Slide {i} ---\n" + "\n".join(slide_chunks))

    combined = "\n\n".join(slide_texts).strip()
    return combined


def extract_text_from_file(filename: str, file_bytes: bytes) -> str:
    """
    Main entrypoint used by the API.
    Chooses extractor based on file extension and returns a big text blob.
    """
    file_type = detect_file_type(filename)

    if file_type == "pdf":
        text = extract_text_from_pdf(file_bytes)
    elif file_type == "pptx":
        text = extract_text_from_pptx(file_bytes)
    else:
        # Should never hit here because detect_file_type already guards
        raise ValueError(f"Unsupported file type: {file_type}")

    # Sanity check: if we got almost nothing, tell the caller instead of
    # sending garbage to the LLM.
    if not text or len(text) < 200:
        raise ValueError(
            "Could not extract meaningful text from this file. "
            "The deck may be mostly images or scanned pages. "
            "Try another file, or add OCR support later."
        )

    return text
