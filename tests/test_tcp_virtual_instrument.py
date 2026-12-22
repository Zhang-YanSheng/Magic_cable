import socket
import time

import pytest

from instruments import InstrumentError, TCP_Virtual_Instrument


def make_instrument(port):
    instrument = TCP_Virtual_Instrument()
    instrument.set_setting("host", "127.0.0.1")
    instrument.set_setting("port", port)
    return instrument


def test_handshake_and_write(server):
    with make_instrument(server.port) as dmd:
        dmd.write("arm")
        dmd.write("load 3\n")  # a trailing newline from the COM port is not doubled
        assert server.wait_for_lines(3) == ["Hello, world", "arm", "load 3"]


def test_no_handshake(server):
    dmd = make_instrument(server.port)
    dmd.set_setting("handshake", "")
    with dmd:
        dmd.write("arm")
        assert server.wait_for_lines(1) == ["arm"]


def test_other_terminator(server):
    dmd = make_instrument(server.port)
    dmd.set_setting("terminator", "\r\n")
    with dmd:
        dmd.write("arm")
        assert server.wait_for_lines(2) == ["Hello, world\r", "arm\r"]


def test_connection_refused():
    probe = socket.create_server(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens on this port now
    dmd = make_instrument(port)
    with pytest.raises(InstrumentError):
        dmd.connect()
    assert not dmd.connected
    assert dmd.sock is None


def test_write_after_server_closes_disconnects(server):
    dmd = make_instrument(server.port)
    dmd.connect()
    assert server.client_connected.wait(2.0)
    server.close()
    # The first send after the server closes can still succeed (it is buffered);
    # a later one fails once the reset arrives.
    with pytest.raises(InstrumentError, match="connection lost"):
        for attempt in range(100):
            dmd.write("arm")
            time.sleep(0.02)
    assert not dmd.connected
    assert dmd.sock is None
