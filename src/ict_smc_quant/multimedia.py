"""Bounded multi-file and multimedia decoding for research ingestion.

Decoding is read-only: no archive extraction, code execution, network access,
broker access, or trading actions. Optional OCR/transcription are intentionally
not enabled by this core module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from html.parser import HTMLParser
import csv
import io
import json
import mimetypes
from pathlib import Path
import re
import struct
import zipfile
from typing import Iterable
import xml.etree.ElementTree as ET

DEFAULT_MAX_FILE_BYTES = 25 * 1024 * 1024
DEFAULT_MAX_BATCH_BYTES = 100 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 2000
MAX_ARCHIVE_UNCOMPRESSED = 100 * 1024 * 1024
MAX_TEXT_CHARS = 2_000_000


@dataclass(frozen=True, slots=True)
class DecodedFile:
    filename: str
    media_type: str
    decoder: str
    sha256: str
    size_bytes: int
    text: str = ""
    metadata: dict[str, object] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DecodeFailure:
    filename: str
    error_type: str
    message: str


@dataclass(frozen=True, slots=True)
class BatchDecodeResult:
    decoded: tuple[DecodedFile, ...]
    failures: tuple[DecodeFailure, ...]
    total_bytes: int

    @property
    def succeeded(self) -> bool:
        return bool(self.decoded) and not self.failures


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        clean = data.strip()
        if clean:
            self.parts.append(clean)


def _zip_kind(data: bytes) -> str | None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            if len(names) > MAX_ARCHIVE_ENTRIES:
                raise ValueError("archive contains too many entries")
            total = sum(info.file_size for info in archive.infolist())
            if total > MAX_ARCHIVE_UNCOMPRESSED:
                raise ValueError("archive expands beyond the safety limit")
            if "[Content_Types].xml" in names:
                if any(n.startswith("word/") for n in names):
                    return "docx"
                if any(n.startswith("xl/") for n in names):
                    return "xlsx"
                if any(n.startswith("ppt/") for n in names):
                    return "pptx"
            return "zip"
    except zipfile.BadZipFile:
        return None


def detect_media_type(filename: str, data: bytes) -> str:
    """Prefer file signatures/package structure over untrusted extensions."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"ID3") or data.startswith(b"\xff\xfb") or data.startswith(b"\xff\xf3"):
        return "audio/mpeg"
    if data.startswith(b"fLaC"):
        return "audio/flac"
    if data.startswith(b"OggS"):
        return "application/ogg"
    if len(data) > 12 and data[4:8] == b"ftyp":
        return "video/mp4"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "audio/wav"
    package = _zip_kind(data)
    if package == "docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if package == "xlsx":
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if package == "pptx":
        return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    if package == "zip":
        return "application/zip"
    # Explicit portable mappings before platform-dependent MIME registry lookup.
    portable = {".csv": "text/csv", ".html": "text/html", ".htm": "text/html",
                ".xml": "application/xml", ".json": "application/json", ".svg": "image/svg+xml",
                ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".jpe": "image/jpeg", ".gif": "image/gif", ".bmp": "image/bmp",
                ".tif": "image/tiff", ".tiff": "image/tiff", ".webp": "image/webp",
                ".ico": "image/vnd.microsoft.icon"}
    suffix = Path(filename).suffix.lower()
    if suffix in portable:
        return portable[suffix]
    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        return guessed
    try:
        data.decode("utf-8")
        return "text/plain"
    except UnicodeDecodeError:
        return "application/octet-stream"


def _xml_text(data: bytes) -> str:
    root = ET.fromstring(data)
    return " ".join(text.strip() for text in root.itertext() if text and text.strip())


def _decode_office(data: bytes, kind: str) -> tuple[str, dict[str, object]]:
    text_parts: list[str] = []
    metadata: dict[str, object] = {"format": kind}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        total = sum(info.file_size for info in archive.infolist())
        if len(names) > MAX_ARCHIVE_ENTRIES or total > MAX_ARCHIVE_UNCOMPRESSED:
            raise ValueError("Office archive exceeds safety limits")
        if kind == "docx":
            targets = [n for n in names if re.fullmatch(r"word/(document|header\d*|footer\d*)\.xml", n)]
            for name in sorted(targets):
                text_parts.append(_xml_text(archive.read(name)))
        elif kind == "pptx":
            targets = sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
            for name in targets:
                text_parts.append(_xml_text(archive.read(name)))
            metadata["slides"] = len(targets)
        elif kind == "xlsx":
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                shared = ["".join(t.text or "" for t in item.iter() if t.tag.endswith("}t"))
                          for item in root if item.tag.endswith("}si")]
            sheets = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
            for sheet in sheets:
                root = ET.fromstring(archive.read(sheet))
                cells: list[str] = []
                for cell in root.iter():
                    if not cell.tag.endswith("}c"):
                        continue
                    value = next((child.text for child in cell if child.tag.endswith("}v")), None)
                    if value is not None:
                        if cell.attrib.get("t") == "s":
                            try:
                                value = shared[int(value)]
                            except (ValueError, IndexError):
                                pass
                        cells.append(str(value))
                text_parts.append(" | ".join(cells))
            metadata["worksheets"] = len(sheets)
    return "\n".join(text_parts), metadata


def _decode_image(data: bytes, media_type: str) -> tuple[str, dict[str, object], tuple[str, ...]]:
    from .image_metadata import inspect_image
    metadata = inspect_image(data, media_type)
    if metadata is None:
        return "", {"media_type": media_type, "metadata_only": True, "pixel_validated": False}, (
            "Unsupported image container; no metadata or pixels inferred.",)
    return "", metadata, ("Bounded image headers only; pixels, EXIF values and OCR are not decoded.",)


def _decode_av(data: bytes, media_type: str, filename: str) -> tuple[str, dict[str, object], tuple[str, ...]]:
    # Metadata-only by default: never execute external codecs on untrusted files.
    metadata: dict[str, object] = {"media_type": media_type, "filename_extension": Path(filename).suffix.lower()}
    warnings = ("Audio/video stream metadata only; install and explicitly invoke a reviewed media pipeline for transcription or frame extraction.",)
    if media_type == "audio/wav" and len(data) >= 44:
        try:
            channels = struct.unpack_from("<H", data, 22)[0]
            sample_rate = struct.unpack_from("<I", data, 24)[0]
            bits = struct.unpack_from("<H", data, 34)[0]
            metadata.update({"channels": channels, "sample_rate_hz": sample_rate, "bits_per_sample": bits})
        except struct.error:
            warnings += ("WAV header could not be fully parsed.",)
    return "", metadata, warnings


def decode_bytes(filename: str, data: bytes, *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES) -> DecodedFile:
    """Decode one in-memory file with size limits and content-based type detection."""
    if not filename or not filename.strip():
        raise ValueError("filename is required")
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if len(data) > max_file_bytes:
        raise ValueError(f"file exceeds maximum size of {max_file_bytes} bytes")
    media_type = detect_media_type(filename, data)
    digest = sha256(data).hexdigest()
    text = ""
    metadata: dict[str, object] = {}
    warnings: tuple[str, ...] = ()
    decoder = "metadata-only"

    if media_type.startswith("text/") or media_type in {"application/json", "application/xml", "image/svg+xml"}:
        decoded = data.decode("utf-8-sig")
        if media_type == "application/json" or Path(filename).suffix.lower() == ".json":
            obj = json.loads(decoded)
            text = json.dumps(obj, ensure_ascii=False, indent=2)
            metadata["top_level_type"] = type(obj).__name__
            decoder = "json"
        elif media_type in {"application/xml", "image/svg+xml"} or Path(filename).suffix.lower() in {".xml", ".svg"}:
            text = _xml_text(data)
            decoder = "xml"
        elif Path(filename).suffix.lower() in {".html", ".htm"}:
            parser = _TextExtractor()
            parser.feed(decoded)
            text = "\n".join(parser.parts)
            decoder = "html"
        elif Path(filename).suffix.lower() == ".csv":
            rows = list(csv.reader(io.StringIO(decoded)))
            text = "\n".join(" | ".join(row) for row in rows)
            metadata["rows"] = len(rows)
            decoder = "csv"
        else:
            text = decoded
            decoder = "text"
    elif media_type == "application/pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            warnings = ("Install the 'documents' extra to extract PDF text.",)
        else:
            reader = PdfReader(io.BytesIO(data), strict=True)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            metadata["pages"] = len(reader.pages)
            decoder = "pdf"
    elif "wordprocessingml" in media_type:
        text, metadata = _decode_office(data, "docx")
        decoder = "docx"
    elif "spreadsheetml" in media_type:
        text, metadata = _decode_office(data, "xlsx")
        decoder = "xlsx"
    elif "presentationml" in media_type:
        text, metadata = _decode_office(data, "pptx")
        decoder = "pptx"
    elif media_type.startswith("image/"):
        text, metadata, warnings = _decode_image(data, media_type)
        decoder = "image-metadata"
    elif media_type.startswith("audio/") or media_type.startswith("video/") or media_type == "application/ogg":
        text, metadata, warnings = _decode_av(data, media_type, filename)
        decoder = "av-metadata"

    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
        warnings += ("Extracted text truncated at configured character limit.",)
    return DecodedFile(filename, media_type, decoder, digest, len(data), text, metadata, warnings)


def decode_path(path: str | Path, *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES) -> DecodedFile:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("input must be a regular non-symlink file")
    size = source.stat().st_size
    if size > max_file_bytes:
        raise ValueError(f"file exceeds maximum size of {max_file_bytes} bytes")
    return decode_bytes(source.name, source.read_bytes(), max_file_bytes=max_file_bytes)


def decode_batch(files: Iterable[tuple[str, bytes]], *,
                 max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                 max_batch_bytes: int = DEFAULT_MAX_BATCH_BYTES) -> BatchDecodeResult:
    """Decode multiple mixed files independently; preserve per-file failures."""
    decoded: list[DecodedFile] = []
    failures: list[DecodeFailure] = []
    total = 0
    for filename, data in files:
        total += len(data)
        if total > max_batch_bytes:
            failures.append(DecodeFailure(filename, "BatchLimitExceeded",
                                          f"batch exceeds {max_batch_bytes} bytes"))
            break
        try:
            decoded.append(decode_bytes(filename, data, max_file_bytes=max_file_bytes))
        except Exception as exc:
            failures.append(DecodeFailure(filename, type(exc).__name__, str(exc)))
    return BatchDecodeResult(tuple(decoded), tuple(failures), total)


def decode_paths(paths: Iterable[str | Path], *,
                 max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                 max_batch_bytes: int = DEFAULT_MAX_BATCH_BYTES) -> BatchDecodeResult:
    """Decode a batch of filesystem paths without following symlinks."""
    decoded: list[DecodedFile] = []
    failures: list[DecodeFailure] = []
    total = 0
    for item in paths:
        path = Path(item)
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("input must be a regular non-symlink file")
            size = path.stat().st_size
            if size > max_file_bytes:
                raise ValueError(f"file exceeds maximum size of {max_file_bytes} bytes")
            if total + size > max_batch_bytes:
                failures.append(DecodeFailure(path.name, "BatchLimitExceeded",
                                              f"batch exceeds {max_batch_bytes} bytes"))
                break
            result = decode_path(path, max_file_bytes=max_file_bytes)
            total += result.size_bytes
            decoded.append(result)
        except Exception as exc:
            failures.append(DecodeFailure(path.name, type(exc).__name__, str(exc)))
    return BatchDecodeResult(tuple(decoded), tuple(failures), total)
