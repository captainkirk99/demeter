"""Block accidental network access in offline tests of the Clay/data pipeline."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import socket

import pytest


@pytest.fixture(autouse=True)
def no_unexpected_network(request, monkeypatch):
    """Allow explicit live tests only; reject socket connects and DNS otherwise."""
    if request.node.get_closest_marker('live'):
        return

    def blocked(*args, **kwargs):
        """Fail immediately if an offline test tries to contact an external service."""
        raise AssertionError('Unexpected outbound network in an offline test')

    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket.socket, 'connect_ex', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
