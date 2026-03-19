"""
Pagination strategies for HTTP APIs.

Supports different pagination mechanisms:
- Cursor-based (Claude Analytics)
- Offset-based (GitHub)
- Link header-based
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional


class PaginationStrategy(ABC):
    """Abstract base class for pagination strategies."""

    @abstractmethod
    def get_next_page_params(self, response: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract next page parameters from response.

        Returns:
            Dict with parameters for next request, or None if no more pages
        """
        pass

    @abstractmethod
    def has_more_pages(self, response: Dict[str, Any]) -> bool:
        """Check if there are more pages."""
        pass


class CursorPagination(PaginationStrategy):
    """
    Cursor-based pagination (Claude Analytics style).

    Response format:
    {
        "data": [...],
        "has_more": true,
        "next_page": "cursor_token"
    }
    """

    def __init__(
        self,
        page_key: str = "page",
        has_more_key: str = "has_more",
        next_page_key: str = "next_page"
    ):
        self.page_key = page_key
        self.has_more_key = has_more_key
        self.next_page_key = next_page_key

    def get_next_page_params(self, response: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        next_page = response.get(self.next_page_key)
        if next_page:
            return {self.page_key: next_page}
        return None

    def has_more_pages(self, response: Dict[str, Any]) -> bool:
        return response.get(self.has_more_key, False)


class OffsetPagination(PaginationStrategy):
    """
    Offset/limit pagination (GitHub style).

    Request format: ?offset=0&limit=100
    """

    def __init__(self, page_size: int = 100):
        self.page_size = page_size
        self.current_offset = 0

    def get_next_page_params(self, response: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        items = response.get("data", [])
        if len(items) < self.page_size:
            return None

        self.current_offset += len(items)
        return {
            "offset": self.current_offset,
            "limit": self.page_size
        }

    def has_more_pages(self, response: Dict[str, Any]) -> bool:
        items = response.get("data", [])
        return len(items) >= self.page_size
