"""Pin both pre-extraction native check protocols, not their trading policy."""
import hashlib
import json
import secrets
import time

import pytest

from ict_smc_quant import native_mt5_check as legacy
from ict_smc_quant import native_adaptive_check as adaptive

NOW = 1700000000
NONCE = "0123456789abcdef" * 2
PROTOCOLS = [
    (legacy, "ICTSMC_CHECK_V1", "ICTSMC_native_check_", "ICTSMC_NativeCheckProbe.mq5",
     "3e266e91ec7a729bb15a893cdc6bcdd7da1370047ae27a0354739b79efaf3d77"),
    (adaptive, "ICTSMC_ADAPTIVE_V1", "ICTSMC_native_adaptive_", "ICTSMC_NativeAdaptiveCheckProbe.mq5",
     "eccd7f8683ff85a87dc912eb386e8790660b0df318ac6c851caa76d06402dedf"),
]


@pytest.fixture(params=PROTOCOLS, ids=["legacy", "adaptive"])
def protocol(request, tmp_path, monkeypatch):
    module, version, prefix, script, sha = request.param
    common = tmp_path / "Common" / "Files"
    common.mkdir(parents=True)
    data = tmp_path / "Terminal"
    scripts = data / "MQL5" / "Scripts"
    scripts.mkdir(parents=True)
    def nonce(nbytes):
        assert nbytes == 16
        return NONCE
    monkeypatch.setattr(secrets, "token_hex", nonce)
    return module, version, prefix, scripts / script, sha, common, data


def prepare(protocol, **kwargs):
    module, _, _, _, _, common, data = protocol
    args = dict(server="MetaQuotes-Demo", login="1234", symbol="XAUUSD.a", side="buy", now=NOW)
    args.update(kwargs)
    return module.prepare(common, data, **args)


@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("clock", ["explicit", "default"])
def test_exact_parent_bytes_and_metadata(protocol, monkeypatch, side, clock):
    module, version, prefix, script, sha, common, _ = protocol
    monkeypatch.setattr(time, "time", lambda: NOW + 0.875)
    receipt = prepare(protocol, side=side, now=NOW + 0.875 if clock == "explicit" else None)
    assert receipt == {
        "status": "native_check_prepared", "challenge": NONCE,
        "script_path": str(script), "script_sha256": sha,
        "expires_in_seconds": 900, "order_authority": False, "order_submitted": False,
    }
    assert hashlib.sha256(script.read_bytes()).hexdigest() == sha
    request = common / (prefix + NONCE + ".req")
    assert request.read_bytes() == (
        f"{version}\r\n{NONCE}\r\nMetaQuotes-Demo\r\n1234\r\nXAUUSD.a\r\n{side}\r\n{NOW}\r\n"
    ).encode("ascii")
    assert set(common.iterdir()) == {request}
    assert module._names(common, NONCE) == tuple(
        common / (prefix + NONCE + suffix) for suffix in (".req", ".reply", ".consumed")
    )
    # Existing identical source reusable; request collision must never overwrite.
    previous = request.read_bytes()
    with pytest.raises(FileExistsError):
        prepare(protocol, side="sell" if side == "buy" else "buy")
    assert request.read_bytes() == previous
    assert hashlib.sha256(script.read_bytes()).hexdigest() == sha


@pytest.mark.parametrize("override", [
    {"server": "demo"}, {"server": " MetaQuotes-Demo"}, {"server": "Broker\nOther"},
    {"login": "0"}, {"login": "01234"}, {"login": "1" * 20}, {"login": 1234},
    {"symbol": "XAU/USD"}, {"symbol": "X" * 81}, {"side": "BUY"}, {"side": "hold"},
])
def test_invalid_scope_writes_nothing(protocol, override):
    _, _, _, script, _, common, _ = protocol
    with pytest.raises(ValueError):
        prepare(protocol, **override)
    assert not script.exists() and not list(common.iterdir())


def test_existing_different_source_not_overwritten(protocol):
    _, _, _, script, _, common, _ = protocol
    script.write_bytes(b"local source")
    with pytest.raises(ValueError, match="refusing overwrite"):
        prepare(protocol)
    assert script.read_bytes() == b"local source"
    assert not list(common.iterdir())


def test_missing_scripts_fails_without_creating_request(protocol):
    _, _, _, script, _, common, _ = protocol
    script.parent.rmdir()
    with pytest.raises(ValueError, match="expected existing directory"):
        prepare(protocol)
    assert not script.exists() and not list(common.iterdir())


@pytest.mark.parametrize("nonce", ["../escape", "A"*32, "0"*31, "0"*33])
def test_bad_challenge_names_rejected(protocol, nonce):
    module, _, _, _, _, common, _ = protocol
    with pytest.raises(ValueError, match="invalid challenge"):
        module._names(common, nonce)


def test_protocol_receipt_scope_expiry_and_consumption(protocol):
    module, version, prefix, _, _, common, _ = protocol
    prepare(protocol)
    req, reply, consumed = module._names(common, NONCE)
    request = req.read_bytes()
    # Both native variants return the same blocked quote scenario, with distinct widths.
    nums = [100000, 0, -1, -1, 0, 0, -1, -1, -1, -1, -1, -1, -1, -1]
    if module is adaptive:
        nums += [0, -1, -1, -1, -1, 0, 100000, 1500]
    tail = (
        f"{NOW+5}\r\ndemo\r\nblocked_quote\r\n0|0|0|0|0|-1|-1|-1|-1|-1\r\n"
        + "|".join(map(str, nums)) + "\r\nEND\r\n"
    ).encode("ascii")
    raw = b"\r\n".join(request.splitlines()[:6]) + b"\r\n" + tail
    different = b"ICTSMC_ADAPTIVE_V1" if module is legacy else b"ICTSMC_CHECK_V1"
    reply.write_bytes(raw.replace(version.encode("ascii"), different, 1))
    with pytest.raises(ValueError, match="scope mismatch"):
        module.verify(common, NONCE, now=NOW + 10)
    assert not consumed.exists()
    reply.write_bytes(raw)
    with pytest.raises(ValueError, match="expired or future"):
        module.verify(common, NONCE, now=NOW + 901)
    assert not consumed.exists()
    result = module.verify(common, NONCE, now=NOW + 10)
    digest = hashlib.sha256(raw).hexdigest()
    assert result["status"] == "blocked_quote" and result["receipt_sha256"] == digest
    for flag in ("order_authority", "order_submitted", "execution_authorized",
                 "broker_risk_authorized", "persistent_risk_reservation_created", "fill_verified"):
        assert result[flag] is False
    assert consumed.read_bytes() == json.dumps({
        "challenge": NONCE, "receipt_sha256": digest, "order_authority": False
    }).encode("ascii")
    with pytest.raises(ValueError, match="already consumed"):
        module.verify(common, NONCE, now=NOW + 10)
