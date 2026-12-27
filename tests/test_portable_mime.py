from unittest.mock import patch
from ict_smc_quant.multimedia import decode_bytes


def test_csv_windows_mime_mapping():
    with patch("ict_smc_quant.multimedia.mimetypes.guess_type", return_value=("application/vnd.ms-excel", None)):
        result = decode_bytes("table.CSV", b"A,B\n1,2")
    assert result.decoder == "csv"
    assert result.text == "A | B\n1 | 2"
