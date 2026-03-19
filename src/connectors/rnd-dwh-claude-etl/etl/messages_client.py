"""
Messages API Client for supplementary token usage data.

Fetches from /v1/organizations/usage_report/messages grouped by api_key_id + model,
then maps api_key_id -> email via /v1/organizations/api_keys.

Used to fill gaps for users who use Claude via API keys directly
(api_actor) and don't appear in the Claude Code Analytics API.
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

import requests
from dotenv import load_dotenv

from core.client.components.retry import ExponentialBackoffRetry, RetryExecutor
from core.client.exceptions import RateLimitError, TransientError

load_dotenv()

logger = logging.getLogger(__name__)

# Cents per million tokens (standard Anthropic public pricing)
_MODEL_PRICING = {
    "claude-opus-4":      {"input": 1500, "output": 7500, "cache_read": 150,  "cache_write": 1875},
    "claude-sonnet-4":    {"input":  300, "output": 1500, "cache_read":  30,  "cache_write":  375},
    "claude-haiku-4":     {"input":   80, "output":  400, "cache_read":   8,  "cache_write":  100},
    "claude-3-5-sonnet":  {"input":  300, "output": 1500, "cache_read":  30,  "cache_write":  375},
    "claude-3-5-haiku":   {"input":   80, "output":  400, "cache_read":   8,  "cache_write":  100},
    "claude-3-opus":      {"input": 1500, "output": 7500, "cache_read": 150,  "cache_write": 1875},
    "claude-3-sonnet":    {"input":  300, "output": 1500, "cache_read":  30,  "cache_write":  375},
    "claude-3-haiku":     {"input":   25, "output":  125, "cache_read":   3,  "cache_write":   30},
}


def _get_model_pricing(model: str) -> Optional[Dict[str, int]]:
    """Return pricing dict for a model by prefix match."""
    for prefix, pricing in _MODEL_PRICING.items():
        if model.startswith(prefix):
            return pricing
    return None


def _calculate_cost_cents(
    model: str,
    tokens_input: int,
    tokens_output: int,
    cache_read: int,
    cache_creation: int,
) -> int:
    """Calculate estimated cost in cents (rounded down to nearest integer)."""
    pricing = _get_model_pricing(model)
    if not pricing:
        return 0
    cost = (
        tokens_input    * pricing["input"]       / 1_000_000
        + tokens_output * pricing["output"]      / 1_000_000
        + cache_read    * pricing["cache_read"]  / 1_000_000
        + cache_creation * pricing["cache_write"] / 1_000_000
    )
    return int(cost)


class MessagesAPIClient:
    BASE_URL = "https://api.anthropic.com"
    USAGE_ENDPOINT = "/v1/organizations/usage_report/messages"
    KEYS_ENDPOINT = "/v1/organizations/api_keys"
    ANTHROPIC_VERSION = "2023-06-01"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("CLAUDE_ADMIN_API_KEY", "")
        self._session = requests.Session()
        self._session.headers.update({
            "anthropic-version": self.ANTHROPIC_VERSION,
            "x-api-key": self.api_key,
        })
        self._key_map_cache: Optional[Dict[str, str]] = None
        self._retry = RetryExecutor(
            strategy=ExponentialBackoffRetry(max_retries=5, base_delay=2.0, max_delay=60.0)
        )

    def _get(self, url: str, params: Dict) -> requests.Response:
        """GET request with retry + rate-limit handling."""
        def _do():
            resp = self._session.get(url, params=params)
            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", 60))
                raise RateLimitError(retry_after=retry_after)
            if resp.status_code >= 500:
                raise TransientError(resp.text, status_code=resp.status_code)
            resp.raise_for_status()
            return resp
        return self._retry.execute(_do)

    def get_api_key_map(self) -> Dict[str, str]:
        """
        Fetch all API keys and return {api_key_id: email}. Cached per instance.
        """
        if self._key_map_cache is not None:
            return self._key_map_cache

        key_map = {}
        params: Dict = {"limit": 1000}
        while True:
            resp = self._get(f"{self.BASE_URL}{self.KEYS_ENDPOINT}", params=params)
            data = resp.json()
            for key in data.get("data", []):
                email = self._email_from_key_name(key.get("name", ""))
                if email:
                    key_map[key["id"]] = email
            if not data.get("has_more"):
                break
            params["after_id"] = data["last_id"]

        logger.info(f"Loaded {len(key_map)} API key -> email mappings")
        self._key_map_cache = key_map
        return key_map

    def fetch_usage_by_email(self, date: str) -> Dict[str, Dict[str, Dict]]:
        """
        Fetch token usage for a date grouped by api_key_id + model, mapped to email.

        Args:
            date: Date in YYYY-MM-DD format

        Returns:
            {email: {model: {uncached_input_tokens, cache_creation_tokens,
                              cache_read_tokens, output_tokens,
                              web_search_requests, estimated_cost_cents}}}
        """
        key_map = self.get_api_key_map()
        next_date = (datetime.strptime(date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")

        # {(email, model): tokens_dict}
        usage: Dict[tuple, Dict] = {}
        params = {
            "starting_at": f"{date}T00:00:00Z",
            "ending_at": f"{next_date}T00:00:00Z",
            "bucket_width": "1d",
            "group_by[]": ["api_key_id", "model"],
        }

        while True:
            resp = self._get(f"{self.BASE_URL}{self.USAGE_ENDPOINT}", params=params)
            data = resp.json()

            for bucket in data.get("data", []):
                for result in bucket.get("results", []):
                    key_id = result.get("api_key_id")
                    if not key_id:
                        continue
                    email = key_map.get(key_id)
                    if not email:
                        continue
                    model = result.get("model") or "unknown"

                    key = (email, model)
                    cc = result.get("cache_creation", {})
                    if key not in usage:
                        usage[key] = {
                            "uncached_input_tokens": 0,
                            "cache_creation_tokens": 0,
                            "cache_read_tokens": 0,
                            "output_tokens": 0,
                            "web_search_requests": 0,
                        }
                    usage[key]["uncached_input_tokens"] += result.get("uncached_input_tokens", 0)
                    usage[key]["cache_creation_tokens"] += (
                        cc.get("ephemeral_5m_input_tokens", 0) + cc.get("ephemeral_1h_input_tokens", 0)
                    )
                    usage[key]["cache_read_tokens"] += result.get("cache_read_input_tokens", 0)
                    usage[key]["output_tokens"] += result.get("output_tokens", 0)
                    usage[key]["web_search_requests"] += (
                        result.get("server_tool_use", {}).get("web_search_requests", 0)
                    )

            if not data.get("has_more"):
                break
            params["page"] = data["next_page"]

        # Restructure to {email: {model: {..., estimated_cost_cents}}}
        result_by_email: Dict[str, Dict[str, Dict]] = {}
        for (email, model), tokens in usage.items():
            if email not in result_by_email:
                result_by_email[email] = {}
            tokens["estimated_cost_cents"] = _calculate_cost_cents(
                model,
                tokens["uncached_input_tokens"],
                tokens["output_tokens"],
                tokens["cache_read_tokens"],
                tokens["cache_creation_tokens"],
            )
            result_by_email[email][model] = tokens

        logger.info(f"Messages API: fetched usage for {len(result_by_email)} users on {date}")
        return result_by_email

    def _email_from_key_name(self, key_name: str) -> str:
        if key_name.startswith("claude_code_key_"):
            name_part = key_name[len("claude_code_key_"):]
            parts = name_part.rsplit("_", 1)
            if len(parts) == 2:
                return f"{parts[0]}@acronis.com"
        return ""

    def close(self):
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
