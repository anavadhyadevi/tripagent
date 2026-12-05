"""Factory and live provider adapter tests without external requests."""
from trip_agent.config import Config
from trip_agent.llm.factory import create_client
from trip_agent.llm.scripted_client import ScriptedClient
from trip_agent.providers.live import LiveProviderBundle
import pytest


def test_factory_selects_scripted_backend() -> None:
    client=create_client(Config(backend="scripted"))
    assert isinstance(client,ScriptedClient)


def test_anthropic_environment_requires_explicit_model(monkeypatch) -> None:
    monkeypatch.setenv("LLM_BACKEND","anthropic")
    monkeypatch.delenv("LLM_MODEL",raising=False)
    with pytest.raises(ValueError,match="LLM_MODEL must be set"):
        Config.from_env()


def test_live_provider_bundle_geocodes_and_routes_with_mock_http(tmp_path,monkeypatch) -> None:
    calls=[]
    class Response:
        status_code=200
        def __init__(self,url): self.url=url
        def raise_for_status(self): pass
        def json(self):
            if "nominatim" in self.url:
                name="A" if "A" in self.last_params["q"] else "B"
                return [{"name":name,"display_name":name,"lat":"12.9","lon":"77.5","importance":.8}]
            return {"routes":[{"duration":1200}]}
    def fake_get(url,params,headers,timeout):
        response=Response(url);response.last_params=params;calls.append((url,headers,timeout));return response
    monkeypatch.setattr("trip_agent.providers.live.requests.get",fake_get)
    provider=LiveProviderBundle(str(tmp_path),expiry_s=3600)
    minutes=provider.travel_minutes("A","B")
    assert minutes==20
    assert len(calls)==3 and all(call[1]["User-Agent"].startswith("TripAgent/") and call[2]==10 for call in calls)
    assert list(tmp_path.glob("*.json"))
