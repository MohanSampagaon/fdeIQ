import pytest

from fdiq.config import Settings
from fdiq.providers import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FastEmbedEmbeddingProvider,
    RemoteEmbeddingProvider,
    ResilientLLMProvider,
    make_embedding_provider,
    make_llm_provider,
)


@pytest.mark.asyncio
async def test_fake_llm_is_explicitly_simulated() -> None:
    result = await FakeLLMProvider().clarify("test")
    assert result["simulated"] is True
    assert "[Simulated AI]" in result["message"]


@pytest.mark.asyncio
async def test_fake_embedding_is_deterministic() -> None:
    provider = FakeEmbeddingProvider()
    first = await provider.embed("requirement")
    second = await provider.embed("requirement")
    assert first == second
    assert len(first) == 32


def test_provider_factories_use_selected_local_and_remote_implementations() -> None:
    settings = Settings(environment="test", ai_provider="ollama")
    llm = make_llm_provider(settings)
    assert isinstance(llm, ResilientLLMProvider)
    assert llm.provider_name == "ollama"
    assert isinstance(make_embedding_provider(settings), FakeEmbeddingProvider)

    fastembed_settings = Settings(environment="test", embeddings_provider="fastembed")
    assert isinstance(make_embedding_provider(fastembed_settings), FastEmbedEmbeddingProvider)

    remote_settings = Settings(
        environment="test",
        embeddings_provider="remote",
        embeddings_api_url="http://localhost:9002/embeddings",
    )
    assert isinstance(make_embedding_provider(remote_settings), RemoteEmbeddingProvider)


def test_remote_embeddings_require_an_explicit_endpoint() -> None:
    with pytest.raises(ValueError, match="EMBEDDINGS_API_URL"):
        Settings(environment="test", embeddings_provider="remote")


def test_anthropic_without_key_visibly_falls_back_to_fake_provider() -> None:
    provider = make_llm_provider(Settings(environment="test", ai_provider="anthropic"))
    assert isinstance(provider, ResilientLLMProvider)
    assert provider.simulated is True
    assert provider.provider_name == "fake"
