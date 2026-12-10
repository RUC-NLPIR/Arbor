"""Tests for the Claude-on-Amazon-Bedrock backend (offline, no AWS calls)."""

from __future__ import annotations

import pytest

from arbor.cli._constants import (
    DEFAULT_CLAUDE_BEDROCK_MODEL,
    canonical_provider,
    default_model_for_provider,
)
from arbor.cli.preflight import PreflightChecker
from arbor.core import create_provider, resolve_backend
from arbor.core.config import AgentConfig
from arbor.core.config_schema import LLMConfig

# Building the client / probing credentials needs the `bedrock` extra.
try:
    import botocore  # noqa: F401
    _HAS_BOTOCORE = True
except ImportError:
    _HAS_BOTOCORE = False
needs_botocore = pytest.mark.skipif(not _HAS_BOTOCORE, reason="needs arbor-agent[bedrock]")


# ── Routing ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("alias", ["anthropic-bedrock", "bedrock", "claude-bedrock", "aws-bedrock"])
def test_aliases_resolve_to_bedrock(alias):
    assert resolve_backend(alias, None, "eu.anthropic.claude-opus-4-8", None) == "anthropic-bedrock"
    assert canonical_provider(alias) == "anthropic-bedrock"


def test_auto_never_picks_bedrock():
    # A Bedrock id under provider=auto still goes through litellm, as before.
    assert resolve_backend("auto", None, "eu.anthropic.claude-opus-4-8", None) != "anthropic-bedrock"


def test_default_model_is_a_bedrock_id():
    assert default_model_for_provider("anthropic-bedrock") == DEFAULT_CLAUDE_BEDROCK_MODEL
    assert LLMConfig(provider="anthropic-bedrock").model == DEFAULT_CLAUDE_BEDROCK_MODEL
    assert LLMConfig(provider="bedrock", model="eu.anthropic.claude-opus-4-8").model == (
        "eu.anthropic.claude-opus-4-8"
    )


# ── Provider construction ────────────────────────────────────────────────────

@needs_botocore
def test_create_provider_builds_bedrock_client(monkeypatch):
    from anthropic import AsyncAnthropicBedrock

    from arbor.core.llm.claude_bedrock import ClaudeBedrockProvider

    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIDEXAMPLE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    p = create_provider(AgentConfig(provider="anthropic-bedrock", model="eu.anthropic.claude-opus-4-8"))
    assert isinstance(p, ClaudeBedrockProvider)
    assert isinstance(p._client, AsyncAnthropicBedrock)
    assert p.aws_region == "eu-central-1"
    assert p.model == "eu.anthropic.claude-opus-4-8"
    # Native Claude request shaping is inherited (adaptive thinking + caching).
    params = p._build_params("sys", [{"role": "user", "content": "hi"}], None, 2048)
    assert params["thinking"] == {"type": "adaptive"}
    assert params["system"][0]["cache_control"] == {"type": "ephemeral"}


@needs_botocore
def test_missing_region_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    with pytest.raises(ValueError, match="AWS_REGION"):
        create_provider(AgentConfig(provider="anthropic-bedrock"))


# ── Preflight ────────────────────────────────────────────────────────────────

@needs_botocore
def test_preflight_needs_region(tmp_path, monkeypatch):
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    r = PreflightChecker(tmp_path, provider="anthropic-bedrock")._check_llm()
    assert r.status == "fail" and "region" in r.message


@needs_botocore
def test_preflight_accepts_aws_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIDEXAMPLE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_BEARER_TOKEN_BEDROCK", raising=False)
    r = PreflightChecker(tmp_path, provider="bedrock")._check_llm()
    assert r.status == "pass", r.message
