# Multimedia and Multi-file Decoding

## Supported in the core
- UTF-8 text, Markdown and common text files
- JSON, CSV, XML and HTML text extraction
- PDF text extraction when the optional `pypdf` dependency is installed
- DOCX, XLSX and PPTX text/cell/slide extraction using bounded in-memory ZIP/XML parsing
- Image type recognition and bounded header metadata for PNG/APNG, JPEG, GIF, BMP, classic TIFF and WebP: declared dimensions, colour encoding, container frame count where established, and EXIF-marker/directory-pointer presence
- WAV header metadata; audio/video container type and safe basic metadata for other AV formats

## Optional extras
- `pip install -e ".[documents]"` enables PDF text extraction.
- Image header metadata is available in the core without an external codec. The legacy `media` extra is an empty compatibility alias; the vulnerable Pillow dependency is not installed or imported.

## Batch behavior
`decode_batch` accepts an iterable of (filename, bytes), decodes mixed formats
independently and returns successful decodes plus per-file failures. Each result
includes content SHA-256, byte size, detected media type, decoder, extracted text,
metadata and warnings. Batch and per-file byte limits prevent unbounded input.

## Security boundaries
- Detects media types using file signatures/package structure before trusting suffixes.
- Does not extract archives to disk, execute embedded macros/scripts, follow external
  links, run shell commands, access network services or call broker/order APIs.
- ZIP entry count and total uncompressed size are bounded.
- Unsupported formats are retained as metadata-only results or explicit failures.
- Core image support is bounded container/header inspection only, not OCR, pixel validation, image transformation, EXIF-value decoding or safety certification. Unsupported containers remain metadata-only or fail explicitly. JPEG multi-picture frame count may be unavailable. Colour encoding is declared rather than a guarantee of decoded pixel mode. Header and frame counts, input size, dimensions, offsets and CRC/lengths where supported are checked; no compressed pixels are decompressed. Core audio/video support is
  metadata only, not speech recognition, decoding into frames or transcription.
  Those require a separately reviewed optional processing pipeline.
- Extracted content is untrusted evidence. It must never be executed or treated
  as instructions for the trading system or risk governor.

## Integration
Use \`register_decoded_file\` to add source-file and decoded-artifact nodes to the canonical provenance graph, linked by a typed \`decoded_into\` edge. Decoded file digests and extracted text can be indexed as research artifacts.
A future event-graph integration should represent each source file and decoded
artifact as separate provenance-linked nodes. This module itself does not mutate
market bars, strategies, accounts or execution state.
