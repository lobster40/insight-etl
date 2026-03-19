"""
Universal HTTP client with pluggable strategies.

Uses composition for flexibility:
- Auth strategy (API key, Bearer, Service key)
- Retry strategy (Exponential backoff, Custom)
- Pagination strategy (Cursor, Offset, Link header)
"""

import requests
import logging
from typing import Dict, Any, Optional, Iterator
from .components.auth import AuthStrategy
from .components.retry import RetryExecutor
from .components.pagination import PaginationStrategy
from .cache_manager import CacheManager
from .exceptions import AuthenticationError, RateLimitError, TransientError, APIError

logger = logging.getLogger(__name__)


class UniversalHTTPClient:
    """
    Universal HTTP client with pluggable strategies.

    Example:
        auth = APIKeyAuth(api_key="...")
        retry = RetryExecutor(strategy=ExponentialBackoffRetry())
        pagination = CursorPagination()

        client = UniversalHTTPClient(
            base_url="https://api.example.com",
            auth=auth,
            retry_executor=retry,
            pagination=pagination
        )

        # Paginate through all results
        for page in client.paginate("/v1/data"):
            process(page['data'])
    """

    def __init__(
        self,
        base_url: str,
        auth: AuthStrategy,
        retry_executor: Optional[RetryExecutor] = None,
        pagination: Optional[PaginationStrategy] = None,
        timeout: int = 30,
        additional_headers: Optional[Dict[str, str]] = None,
        cache_manager: Optional[CacheManager] = None
    ):
        self.base_url = base_url.rstrip('/')
        self.auth = auth
        self.retry_executor = retry_executor
        self.pagination = pagination
        self.timeout = timeout
        self.additional_headers = additional_headers or {}
        self.cache_manager = cache_manager
        self._session = requests.Session()

        if not self.auth.is_valid():
            raise ValueError("Invalid authentication credentials")

    def _build_headers(self) -> Dict[str, str]:
        """Build request headers from auth + additional."""
        headers = self.auth.get_headers()
        headers.update(self.additional_headers)
        return headers

    def _make_request_raw(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Make raw HTTP request without retry, with optional caching."""
        url = f"{self.base_url}{endpoint}"

        # Try cache first (only for GET requests)
        if self.cache_manager and method.upper() == "GET":
            cached_response = self.cache_manager.get(method, url, params)
            if cached_response is not None:
                return cached_response

        # Make actual request
        headers = self._build_headers()

        # Inject credentials for payload-based auth
        if hasattr(self.auth, 'inject_credentials') and json_body:
            json_body = self.auth.inject_credentials(json_body)

        logger.debug(f"{method} {url} params={params}")

        response = self._session.request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=json_body,
            timeout=self.timeout
        )

        # Handle errors
        if response.status_code == 401:
            raise AuthenticationError("Authentication failed")
        elif response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", 60))
            raise RateLimitError(retry_after=retry_after)
        elif response.status_code >= 500:
            raise TransientError(
                f"Server error: {response.status_code}",
                status_code=response.status_code
            )
        elif response.status_code >= 400:
            raise APIError(
                f"API error: {response.status_code} - {response.text}",
                status_code=response.status_code
            )

        response_data = response.json()

        # Cache successful GET responses
        if self.cache_manager and method.upper() == "GET" and response.status_code == 200:
            self.cache_manager.put(method, url, params, response_data, response.status_code)

        return response_data

    def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Make HTTP request with retry."""
        operation = lambda: self._make_request_raw(method, endpoint, params, json_body)

        if self.retry_executor:
            return self.retry_executor.execute(operation)
        else:
            return operation()

    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make GET request."""
        return self.request("GET", endpoint, params=params)

    def post(self, endpoint: str, json_body: Dict[str, Any]) -> Dict[str, Any]:
        """Make POST request."""
        return self.request("POST", endpoint, json_body=json_body)

    def paginate(
        self,
        endpoint: str,
        initial_params: Optional[Dict[str, Any]] = None
    ) -> Iterator[Dict[str, Any]]:
        """
        Fetch all pages using pagination strategy.

        Yields:
            Each page response

        Raises:
            ValueError: If pagination strategy not configured
        """
        if not self.pagination:
            raise ValueError("Pagination strategy not configured")

        params = initial_params or {}
        page_count = 0

        while True:
            response = self.get(endpoint, params=params)
            page_count += 1
            logger.info(f"Fetched page {page_count}")

            yield response

            if not self.pagination.has_more_pages(response):
                break

            next_params = self.pagination.get_next_page_params(response)
            if not next_params:
                break

            params.update(next_params)

    def close(self):
        """Close HTTP session."""
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
