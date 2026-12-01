"""Shared test fixtures.

* Real outbound network connections are blocked for every test.
* Every test runs with no Spec-to-Backlog env vars and inside an empty temp
  directory, so a developer's own environment or ``.env`` cannot leak in.
"""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

from spec2backlog.config import Settings, load_settings

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[2]

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testserver"}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


class NetworkBlockedError(RuntimeError):
    """Raised when a test attempts a real outbound network connection."""


def _is_local(address: object) -> bool:
    if isinstance(address, (str, bytes)):  # unix domain socket path
        return True
    if isinstance(address, tuple) and address:
        return str(address[0]) in _LOOPBACK_HOSTS
    return False


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def guarded_connect(self: socket.socket, address: object) -> None:
        if not _is_local(address):
            raise NetworkBlockedError(f"Blocked outbound connection to {address!r} during tests")
        return _real_connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: object) -> int:
        if not _is_local(address):
            raise NetworkBlockedError(f"Blocked outbound connection to {address!r} during tests")
        return _real_connect_ex(self, address)

    def guarded_getaddrinfo(host, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host is not None and str(host) not in _LOOPBACK_HOSTS:
            raise NetworkBlockedError(f"Blocked DNS lookup of {host!r} during tests")
        return _real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def fake_settings() -> Settings:
    return load_settings(llm_provider="fake")
