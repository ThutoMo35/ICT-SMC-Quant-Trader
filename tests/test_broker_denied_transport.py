"""Rejected browser requests must not close over a pending small body."""
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
import socket
from threading import Thread
from http.server import ThreadingHTTPServer
import http.client
import json

import pytest

from ict_smc_quant.broker_manager import make_handler


def handler_for(path="/api/mt5/account-risk", host="127.0.0.1:8765",
                origin=None, lengths=("2",), transfer=None):
    state = Mock()
    cls = make_handler(state)
    handler = cls.__new__(cls)
    handler.path = path
    handler.headers = Message()
    handler.headers["Host"] = host
    if origin is not None:
        handler.headers["Origin"] = origin
    for length in lengths:
        handler.headers["Content-Length"] = length
    if transfer is not None:
        handler.headers["Transfer-Encoding"] = transfer
    handler.client_address = ("127.0.0.1", 1)
    handler.server = Mock(server_port=8765)
    handler.connection = Mock()
    handler.connection.gettimeout.return_value = None
    handler.rfile = BytesIO(b"{}")
    handler.close_connection = False
    handler._json = Mock()
    return handler, state


@pytest.mark.parametrize("path,host,origin", [
    ("/api/mt5/account-risk", "127.0.0.1:8765", None),
    ("/api/mt5/account-risk", "127.0.0.1:8765", "http://127.0.0.1:8765.evil"),
    ("/api/mt4/heartbeat", "127.0.0.1:8765", "http://evil"),
    ("/api/mt5/account-risk", "evil", "http://evil"),
])
def test_denied_small_body_discarded_before_response(path,host,origin):
    h, s = handler_for(path,host,origin)
    seen = []
    h._json.side_effect = lambda code, data: seen.append((code,h.rfile.tell(),h.close_connection))
    h.do_POST()
    assert seen == [(403,2,True)]
    h.connection.settimeout.assert_called()
    assert h.connection.settimeout.call_args.args == (None,)
    assert not s.mock_calls


@pytest.mark.parametrize("lengths,transfer", [
    ((),None), (("0",),None), (("-1",),None), (("16385",),None),
    (("2","2"),None), (("2",),"chunked"), (("wrong",),None),
    (("9"*100,),None),
])
def test_denied_invalid_framing_not_consumed(lengths,transfer):
    h, s = handler_for(lengths=lengths,transfer=transfer)
    h.do_POST()
    assert h.rfile.tell() == 0
    assert h.close_connection is True
    assert h._json.call_args.args[0] == 403
    h.connection.settimeout.assert_not_called()
    assert not s.mock_calls


@pytest.mark.parametrize("failure", [socket.timeout("timeout"), ConnectionResetError()])
def test_denied_interrupted_body_still_rejected(failure):
    h, s = handler_for()
    h.rfile = Mock()
    h.rfile.read1.side_effect = failure
    h.do_POST()
    h.rfile.read1.assert_called_once_with(2)
    assert h._json.call_args.args[0] == 403
    assert h.connection.settimeout.call_args.args == (None,)
    assert not s.mock_calls


def test_slow_denied_body_has_bounded_wait():
    state = Mock()
    server = ThreadingHTTPServer(("127.0.0.1",0),make_handler(state))
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with socket.create_connection(("127.0.0.1",server.server_port),timeout=2) as sock:
            sock.sendall((f"POST /api/mt5/account-risk HTTP/1.1\r\n"
                          f"Host: 127.0.0.1:{server.server_port}\r\n"
                          "Content-Length: 2\r\nOrigin: http://evil\r\n\r\n").encode())
            # No request body at all. A bounded discard must still deny.
            response = http.client.HTTPResponse(sock)
            response.begin()
            assert response.status == 403
            assert "error" in json.loads(response.read())
        assert not state.mock_calls
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_denied_body_discard_uses_one_absolute_deadline(monkeypatch):
    from ict_smc_quant import broker_manager
    h, s = handler_for(lengths=("10",))
    h.rfile = Mock()
    h.rfile.read1.return_value = b"x"
    times = iter([1.0, 1.1, 1.26])
    monkeypatch.setattr(broker_manager.time, "monotonic", lambda: next(times))
    h.do_POST()
    h.rfile.read1.assert_called_once_with(10)
    assert h.connection.settimeout.call_args_list[0].args[0] == pytest.approx(0.15)
    assert h.connection.settimeout.call_args.args == (None,)
    assert h._json.call_args.args[0] == 403
    assert not s.mock_calls


def test_denied_non_json_bytes_discarded_only_to_declared_length():
    h, s = handler_for(lengths=("3",))
    h.rfile = BytesIO(b"\xff\x00\xfeextra")
    h.do_POST()
    assert h.rfile.read() == b"extra"
    assert h._json.call_args.args[0] == 403
    assert not s.mock_calls
