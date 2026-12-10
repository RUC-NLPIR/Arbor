"""Claude on Amazon Bedrock via the Anthropic SDK's Bedrock client.

Uses ``anthropic.AsyncAnthropicBedrock`` (bedrock-runtime ``InvokeModel``), so
requests keep the native Anthropic Messages shape — prompt caching, thinking
and tool use work exactly as in :class:`ClaudeProvider`. Only the transport and
auth change: requests are SigV4-signed with the standard AWS credential chain
(``AWS_PROFILE``, SSO, env keys, instance role, ...), or sent with a Bedrock API
key when one is configured.

Model ids are Bedrock ids or inference profiles, e.g.
``eu.anthropic.claude-opus-4-8`` or ``global.anthropic.claude-sonnet-5``.
Requires the ``bedrock`` extra: ``pip install arbor-agent[bedrock]``.
"""

from __future__ import annotations

import os
from typing import Any

from ..config_schema import DEFAULT_BEDROCK_CLAUDE_MODEL
from .claude import ClaudeProvider


def resolve_aws_region(explicit: str | None = None) -> str | None:
    """Region for Bedrock: explicit value, then AWS_REGION / AWS_DEFAULT_REGION."""
    return explicit or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")


class ClaudeBedrockProvider(ClaudeProvider):
    """:class:`ClaudeProvider` with an ``AsyncAnthropicBedrock`` transport."""

    def __init__(
        self,
        model: str = DEFAULT_BEDROCK_CLAUDE_MODEL,
        api_key: str | None = None,
        base_url: str | None = None,
        max_retries: int = 3,
        timeout: float = 300.0,
        reasoning_effort: str | None = "high",
        thinking_budget_tokens: int | None = None,
        aws_region: str | None = None,
        aws_profile: str | None = None,
    ):
        try:
            from anthropic import AsyncAnthropicBedrock
            import botocore  # noqa: F401  (the Bedrock client signs with botocore)
        except ImportError as exc:  # pragma: no cover - depends on install extras
            raise ImportError(
                "provider=anthropic-bedrock needs the AWS extras: "
                "pip install 'arbor-agent[bedrock]'"
            ) from exc

        # Build the base provider with a placeholder key so we inherit the
        # tokenizer/thinking setup, then swap in the Bedrock client.
        super().__init__(
            model=model,
            api_key="bedrock-placeholder",
            base_url=None,
            max_retries=max_retries,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
            thinking_budget_tokens=thinking_budget_tokens,
        )
        self.base_url = base_url
        self.aws_region = resolve_aws_region(aws_region)
        if not self.aws_region:
            raise ValueError(
                "provider=anthropic-bedrock needs an AWS region: "
                "export AWS_REGION=<region> (e.g. eu-central-1)"
            )

        client_kwargs: dict[str, Any] = {
            "aws_region": self.aws_region,
            "max_retries": max_retries,
            "timeout": timeout,
        }
        profile = aws_profile or os.environ.get("AWS_PROFILE")
        if profile:
            client_kwargs["aws_profile"] = profile
        # A Bedrock API key (bearer token) replaces SigV4 when given; otherwise
        # the SDK falls back to AWS_BEARER_TOKEN_BEDROCK, then the AWS chain.
        if api_key:
            client_kwargs["api_key"] = api_key
        if base_url:
            client_kwargs["base_url"] = base_url
        self._client = AsyncAnthropicBedrock(**client_kwargs)
