import io
import json
import unittest
import tempfile
from pathlib import Path
import zipfile

from ict_smc_quant.multimedia import decode_batch, decode_bytes, decode_paths, detect_media_type


class MultimediaDecoderTests(unittest.TestCase):
    def test_text_and_json(self):
        txt = decode_bytes("notes.txt", b"hello\nworld")
        self.assertEqual(txt.text, "hello\nworld")
        parsed = decode_bytes("data.json", b'{"price": 12}')
        self.assertEqual(parsed.decoder, "json")
        self.assertIn('"price": 12', parsed.text)

    def test_csv_html_and_xml(self):
        self.assertIn("A | B", decode_bytes("table.csv", b"A,B\n1,2").text)
        self.assertIn("visible text", decode_bytes("page.html", b"<html><script>bad</script><p>visible text</p></html>").text)
        self.assertEqual(decode_bytes("doc.xml", b"<root><v>42</v></root>").text, "42")

    def test_content_signature_overrides_wrong_extension(self):
        self.assertEqual(detect_media_type("renamed.bin", b"%PDF-1.7"), "application/pdf")
        self.assertEqual(detect_media_type("wrong.txt", b"\x89PNG\r\n\x1a\nrest"), "image/png")

    def test_docx_extraction_without_extraction_to_disk(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<w:document xmlns:w='urn:w'><w:p><w:t>Hello Office</w:t></w:p></w:document>")
        result = decode_bytes("report.docx", buffer.getvalue())
        self.assertEqual(result.decoder, "docx")
        self.assertIn("Hello Office", result.text)

    def test_batch_continues_after_bad_file(self):
        batch = decode_batch([("ok.txt", b"ok"), ("bad.json", b"{broken"), ("also.txt", b"done")])
        self.assertEqual(len(batch.decoded), 2)
        self.assertEqual(len(batch.failures), 1)

    def test_multi_path_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "a.txt"
            second = Path(folder) / "b.json"
            first.write_text("one", encoding="utf-8")
            second.write_text('{"two": 2}', encoding="utf-8")
            result = decode_paths([first, second])
            self.assertEqual(len(result.decoded), 2)
            self.assertEqual(result.failures, ())

    def test_size_limit(self):
        with self.assertRaisesRegex(ValueError, "maximum size"):
            decode_bytes("large.txt", b"12345", max_file_bytes=4)

    def test_wav_header_metadata(self):
        wav = bytearray(44)
        wav[0:4] = b"RIFF"
        wav[8:12] = b"WAVE"
        wav[22:24] = (2).to_bytes(2, "little")
        wav[24:28] = (48000).to_bytes(4, "little")
        wav[34:36] = (16).to_bytes(2, "little")
        result = decode_bytes("audio.wav", bytes(wav))
        self.assertEqual(result.metadata["sample_rate_hz"], 48000)


if __name__ == "__main__":
    unittest.main()
