"""
Normalizer/Mapper для Claude Analytics ETL.

Трансформирует API response в database-ready records.
"""

from typing import Dict, Any, List, Tuple


class Normalizer:
    """
    Transform Claude Analytics API responses в нормализованные records.

    Maps UsageRecord → (usage_metrics_daily, usage_model_breakdown[])
    """

    def normalize_record(self, api_record: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Normalize single API usage record.

        Args:
            api_record: Raw API response record (UsageRecord schema)

        Returns:
            Tuple of (metrics_record, model_breakdown_records)
        """
        # Extract actor info
        actor = api_record.get("actor", {})
        actor_type = actor.get("type", "user_actor")
        actor_key = self._extract_actor_key(actor)

        # Keep date as-is from API (ISO format: 2026-01-14T00:00:00Z)
        date = api_record.get("date", "")

        # Extract core metrics
        core_metrics = api_record.get("core_metrics", {})
        lines_of_code = core_metrics.get("lines_of_code", {})

        # Extract tool actions
        tool_actions = api_record.get("tool_actions", {})

        # Build metrics record
        metrics_record = {
            "date": date,
            "actor_type": actor_type,
            "actor_key": actor_key,
            "organization_id": api_record.get("organization_id"),
            "customer_type": api_record.get("customer_type"),
            "terminal_type": api_record.get("terminal_type"),
            "num_sessions": core_metrics.get("num_sessions", 0),
            "loc_added": lines_of_code.get("added", 0),
            "loc_removed": lines_of_code.get("removed", 0),
            "commits_by_claude_code": core_metrics.get("commits_by_claude_code", 0),
            "pull_requests_by_claude_code": core_metrics.get("pull_requests_by_claude_code", 0),
            "edit_tool_accepted": self._get_tool_metric(tool_actions, "edit_tool", "accepted"),
            "edit_tool_rejected": self._get_tool_metric(tool_actions, "edit_tool", "rejected"),
            "multi_edit_tool_accepted": self._get_tool_metric(tool_actions, "multi_edit_tool", "accepted"),
            "multi_edit_tool_rejected": self._get_tool_metric(tool_actions, "multi_edit_tool", "rejected"),
            "write_tool_accepted": self._get_tool_metric(tool_actions, "write_tool", "accepted"),
            "write_tool_rejected": self._get_tool_metric(tool_actions, "write_tool", "rejected"),
            "notebook_edit_tool_accepted": self._get_tool_metric(tool_actions, "notebook_edit_tool", "accepted"),
            "notebook_edit_tool_rejected": self._get_tool_metric(tool_actions, "notebook_edit_tool", "rejected"),
        }

        # Build model breakdown records
        model_breakdown_records = self._normalize_model_breakdown(
            api_record.get("model_breakdown", []),
            date=date,
            actor_type=actor_type,
            actor_key=actor_key
        )

        return metrics_record, model_breakdown_records

    def _extract_actor_key(self, actor: Dict[str, Any]) -> str:
        """Extract actor key (email) based on actor type."""
        actor_type = actor.get("type", "user_actor")
        if actor_type == "user_actor":
            return actor.get("email_address", "")
        elif actor_type == "api_actor":
            api_key_name = actor.get("api_key_name", "")
            return self._extract_email_from_api_key(api_key_name)
        return ""

    def _extract_email_from_api_key(self, api_key_name: str) -> str:
        """
        Extract email from API key name.

        Format: claude_code_key_{firstname}.{lastname}_{suffix} -> {firstname}.{lastname}@acronis.com
        Fallback: return original key if pattern doesn't match
        """
        if not api_key_name:
            return ""

        # Pattern: claude_code_key_{name}_{suffix}
        if api_key_name.startswith("claude_code_key_"):
            # Remove prefix
            name_part = api_key_name[len("claude_code_key_"):]
            # Split by last underscore to remove suffix
            parts = name_part.rsplit("_", 1)
            if len(parts) == 2:
                user_name = parts[0]  # firstname.lastname
                return f"{user_name}@acronis.com"

        # Fallback: return original if pattern doesn't match
        return api_key_name

    def _get_tool_metric(self, tool_actions: Dict[str, Any], tool_name: str, metric: str) -> int:
        """Safely extract tool action metric."""
        tool = tool_actions.get(tool_name, {})
        return tool.get(metric, 0) if tool else 0

    def _normalize_model_breakdown(
        self,
        model_breakdown: List[Dict[str, Any]],
        date: str,
        actor_type: str,
        actor_key: str
    ) -> List[Dict[str, Any]]:
        """Normalize model breakdown records."""
        records = []
        for item in model_breakdown:
            tokens = item.get("tokens", {})
            estimated_cost = item.get("estimated_cost", {})

            records.append({
                "date": date,
                "actor_type": actor_type,
                "actor_key": actor_key,
                "model": item.get("model", ""),
                "tokens_input": tokens.get("input", 0),
                "tokens_output": tokens.get("output", 0),
                "tokens_cache_read": tokens.get("cache_read", 0),
                "tokens_cache_creation": tokens.get("cache_creation", 0),
                "estimated_cost_cents": estimated_cost.get("amount", 0),
                "estimated_cost_currency": estimated_cost.get("currency", "USD"),
            })
        return records

    def normalize_batch(self, api_records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Normalize batch of API records.

        Args:
            api_records: List of raw API records

        Returns:
            Tuple of (metrics_records, model_breakdown_records)
        """
        all_metrics = []
        all_model_breakdowns = []

        for record in api_records:
            metrics, breakdowns = self.normalize_record(record)
            all_metrics.append(metrics)
            all_model_breakdowns.extend(breakdowns)

        return all_metrics, all_model_breakdowns
