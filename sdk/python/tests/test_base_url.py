import pytest

from openproxy import AsyncOpenProxy, OpenProxy

CLIENTS = [OpenProxy, AsyncOpenProxy]


@pytest.mark.parametrize("client", CLIENTS)
def test_without_an_address_the_client_says_what_to_set(client, monkeypatch):
    monkeypatch.delenv("OPENPROXY_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="OPENPROXY_BASE_URL"):
        client(api_key="opai_test")


@pytest.mark.parametrize("client", CLIENTS)
def test_the_address_can_come_from_the_environment(client, monkeypatch):
    monkeypatch.setenv("OPENPROXY_BASE_URL", "https://gateway.example.com/")
    assert client(api_key="opai_test").base_url == "https://gateway.example.com"


def test_a_given_address_wins_over_the_environment(monkeypatch):
    monkeypatch.setenv("OPENPROXY_BASE_URL", "https://other.example.com")
    assert OpenProxy(api_key="opai_test", base_url="http://localhost:8000").base_url == "http://localhost:8000"
