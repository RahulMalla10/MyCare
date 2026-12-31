from __future__ import annotations

import hashlib
import io
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from pdfminer.pdfdocument import PDFException
from pdfminer.pdfparser import PDFSyntaxError
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError, PdfStreamError

from app.core.config import Settings


PDF_MIME = "application/pdf"
JPEG_MIME = "image/jpeg"
PNG_MIME = "image/png"
FILE_EXTENSIONS = {PDF_MIME: ".pdf", JPEG_MIME: ".jpg", PNG_MIME: ".png"}
PDF_SIGNATURE = b"%PDF-"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class DocumentValidationError(ValueError):
    pass


class DocumentExtractionError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExtractedDocument:
    mime_type: str
    sha256: str
    pages: list[str]
    status: str
    error: str | None = None


def _sniff_mime(data: bytes) -> str:
    if data.startswith(PDF_SIGNATURE):
        return PDF_MIME
    if data.startswith(PNG_SIGNATURE):
        return PNG_MIME
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG_MIME
    raise DocumentValidationError("File content is not a supported PDF, JPEG, or PNG.")


def validate_document(data: bytes, filename: str, settings: Settings) -> str:
    if not data:
        raise DocumentValidationError("The selected file is empty.")
    if len(data) > settings.max_document_bytes:
        raise DocumentValidationError(
            f"File is larger than the {settings.max_document_bytes // (1024 * 1024)} MB limit."
        )

    mime_type = _sniff_mime(data)
    suffix = Path(filename).suffix.lower()
    expected_suffixes = {
        PDF_MIME: {".pdf"},
        JPEG_MIME: {".jpg", ".jpeg"},
        PNG_MIME: {".png"},
    }
    if suffix not in expected_suffixes[mime_type]:
        raise DocumentValidationError("File extension does not match its content.")

    if mime_type == PDF_MIME:
        try:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise DocumentValidationError("Password-protected PDFs are not supported.")
            page_count = len(reader.pages)
        except DocumentValidationError:
            raise
        except (OSError, ValueError, PdfReadError, PdfStreamError) as error:
            raise DocumentValidationError("The PDF file could not be read.") from error
        if page_count == 0:
            raise DocumentValidationError("The PDF has no pages.")
        if page_count > settings.max_document_pages:
            raise DocumentValidationError(f"PDF exceeds the {settings.max_document_pages}-page limit.")
    else:
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG"}:
                    raise DocumentValidationError("Image content is not a supported JPEG or PNG.")
                width, height = image.size
                if width * height > settings.max_image_pixels:
                    raise DocumentValidationError("Image dimensions exceed the supported limit.")
                image.verify()
        except DocumentValidationError:
            raise
        except (OSError, ValueError, UnidentifiedImageError) as error:
            raise DocumentValidationError("The image file could not be read.") from error
    return mime_type


def _run_tesseract(image_path: Path, settings: Settings) -> str:
    try:
        completed = subprocess.run(
            [settings.tesseract_command, str(image_path), "stdout", "-l", "eng"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError as error:
        raise DocumentExtractionError("Local OCR is unavailable; install Tesseract to extract image text.") from error
    except subprocess.TimeoutExpired as error:
        raise DocumentExtractionError("Local OCR timed out while extracting this page.") from error
    except subprocess.CalledProcessError as error:
        raise DocumentExtractionError("Local OCR could not extract text from this page.") from error
    return completed.stdout.strip()


def _extract_image(data: bytes, mime_type: str, settings: Settings, temp_dir: Path) -> str:
    image_path = temp_dir / f"image{FILE_EXTENSIONS[mime_type]}"
    image_path.write_bytes(data)
    return _run_tesseract(image_path, settings)


def extract_document(data: bytes, mime_type: str, settings: Settings) -> ExtractedDocument:
    digest = hashlib.sha256(data).hexdigest()
    pages: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="mycare-ocr-") as temporary_directory:
            temp_dir = Path(temporary_directory)
            if mime_type in {JPEG_MIME, PNG_MIME}:
                text = _extract_image(data, mime_type, settings, temp_dir)
                pages = [text]
            elif mime_type == PDF_MIME:
                with pdfplumber.open(io.BytesIO(data)) as pdf:
                    if len(pdf.pages) > settings.max_document_pages:
                        raise DocumentValidationError(
                            f"PDF exceeds the {settings.max_document_pages}-page limit."
                        )
                    rendered_pdf = pdfium.PdfDocument(data)
                    try:
                        for index, page in enumerate(pdf.pages):
                            text = page.extract_text() or ""
                            if not text.strip():
                                rendered_page = rendered_pdf[index]
                                image = rendered_page.render(scale=2).to_pil()
                                image_path = temp_dir / f"page-{index + 1}.png"
                                image.save(image_path, format="PNG")
                                text = _run_tesseract(image_path, settings)
                            pages.append(text.strip())
                    finally:
                        rendered_pdf.close()
            else:
                raise DocumentValidationError("Unsupported document format.")
    except DocumentValidationError:
        raise
    except DocumentExtractionError as error:
        return ExtractedDocument(mime_type, digest, pages, "failed", str(error))
    except (OSError, ValueError, RuntimeError, PDFException, PDFSyntaxError, pdfium.PdfiumError) as error:
        return ExtractedDocument(mime_type, digest, pages, "failed", "Document text extraction failed.")

    if not any(page.strip() for page in pages):
        return ExtractedDocument(mime_type, digest, pages, "no_text")
    return ExtractedDocument(mime_type, digest, pages, "complete")


def normalize_evidence(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()
