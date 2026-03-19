"""
Singer.io format exporter for Claude Analytics data.

Singer format: https://github.com/singer-io/getting-started/blob/master/docs/SPEC.md
"""

import json
import sys
import logging
from typing import Dict, Any, Optional

from .base_exporter import BaseExporter

logger = logging.getLogger(__name__)


class SingerExporter(BaseExporter):
    """
    Export all Claude Analytics tables in Singer.io format to stdout.

    Emits SCHEMA, RECORD, and STATE messages for each table.
    """

    # Singer schemas for Claude Analytics tables

    USAGE_METRICS_DAILY_SCHEMA = {
        "type": "object",
        "properties": {
            "date": {"type": "string"},
            "actor_type": {"type": "string"},
            "actor_key": {"type": "string"},
            "organization_id": {"type": ["string", "null"]},
            "customer_type": {"type": ["string", "null"]},
            "terminal_type": {"type": "string"},
            "num_sessions": {"type": "integer"},
            "loc_added": {"type": "integer"},
            "loc_removed": {"type": "integer"},
            "commits_by_claude_code": {"type": "integer"},
            "pull_requests_by_claude_code": {"type": "integer"},
            "edit_tool_accepted": {"type": "integer"},
            "edit_tool_rejected": {"type": "integer"},
            "multi_edit_tool_accepted": {"type": "integer"},
            "multi_edit_tool_rejected": {"type": "integer"},
            "write_tool_accepted": {"type": "integer"},
            "write_tool_rejected": {"type": "integer"},
            "notebook_edit_tool_accepted": {"type": "integer"},
            "notebook_edit_tool_rejected": {"type": "integer"}
        },
        "required": ["date", "actor_type", "actor_key"]
    }

    USAGE_MODEL_BREAKDOWN_SCHEMA = {
        "type": "object",
        "properties": {
            "date": {"type": "string"},
            "actor_type": {"type": "string"},
            "actor_key": {"type": "string"},
            "model": {"type": "string"},
            "tokens_input": {"type": "integer"},
            "tokens_output": {"type": "integer"},
            "tokens_cache_read": {"type": "integer"},
            "tokens_cache_creation": {"type": "integer"},
            "estimated_cost_cents": {"type": "integer"},
            "estimated_cost_currency": {"type": "string"}
        },
        "required": ["date", "actor_type", "actor_key", "model"]
    }

    def __init__(self, state_manager, state: Optional[Dict[str, Any]] = None):
        """
        Initialize Singer exporter.

        Args:
            state_manager: ClaudeStateExtensions instance
            state: Optional state dict
        """
        super().__init__(state_manager, state)

    def emit_schema(self, stream: str, schema: dict, key_properties: list):
        """Emit Singer SCHEMA message."""
        message = {
            "type": "SCHEMA",
            "stream": stream,
            "schema": schema,
            "key_properties": key_properties
        }
        print(json.dumps(message))
        sys.stdout.flush()

    def emit_record(self, stream: str, record: Dict[str, Any]):
        """Emit Singer RECORD message."""
        message = {
            "type": "RECORD",
            "stream": stream,
            "record": record
        }
        print(json.dumps(message))
        sys.stdout.flush()

    def emit_state(self):
        """Emit Singer STATE message."""
        message = {
            "type": "STATE",
            "value": self.get_state()
        }
        print(json.dumps(message))
        sys.stdout.flush()

    def export(self) -> Dict[str, Any]:
        """
        Export all tables in Singer format to stdout.

        Returns:
            Dictionary with 'state' dict
        """
        # Fetch data from all tables
        usage_metrics = self.fetch_usage_metrics_daily()
        model_breakdown = self.fetch_usage_model_breakdown()

        # Export usage_metrics
        self.emit_schema('claude_usage_metrics', self.USAGE_METRICS_DAILY_SCHEMA,
                        ['date', 'actor_type', 'actor_key', 'terminal_type'])
        for metric in usage_metrics:
            self.emit_record('claude_usage_metrics', metric)

        # Export model_breakdown
        self.emit_schema('claude_model_breakdown', self.USAGE_MODEL_BREAKDOWN_SCHEMA,
                        ['date', 'actor_type', 'actor_key', 'model'])
        for record in model_breakdown:
            self.emit_record('claude_model_breakdown', record)

        # Emit final state
        self.emit_state()

        logger.info(f"Exported {len(usage_metrics)} usage_metrics and "
                   f"{len(model_breakdown)} model_breakdown records in Singer format")

        return {'state': self.get_state()}
