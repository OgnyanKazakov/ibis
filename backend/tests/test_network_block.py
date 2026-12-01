import socket

import pytest

from conftest import NetworkBlockedError


def test_external_hostname_connection_is_blocked() -> None:
    with pytest.raises(NetworkBlockedError, match="example.com"):
        socket.create_connection(("example.com", 80), timeout=1)


def test_external_ip_connection_is_blocked() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(NetworkBlockedError, match="203.0.113.1"):
            sock.connect(("203.0.113.1", 80))
    finally:
        sock.close()
