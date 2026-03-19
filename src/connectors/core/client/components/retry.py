"""
Retry strategies for HTTP requests.

Implements exponential backoff and other retry patterns.
"""

from abc import ABC, abstractmethod
import time
import logging
from typing import Callable, TypeVar

T = TypeVar('T')
logger = logging.getLogger(__name__)


class RetryStrategy(ABC):
    """Abstract base class for retry strategies."""

    @abstractmethod
    def should_retry(self, attempt: int, exception: Exception) -> bool:
        """Determine if request should be retried."""
        pass

    @abstractmethod
    def get_wait_time(self, attempt: int, exception: Exception) -> float:
        """Calculate wait time before retry."""
        pass


class ExponentialBackoffRetry(RetryStrategy):
    """
    Exponential backoff retry strategy.

    Implements: wait_time = base_delay ^ attempt
    """

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 2.0,
        max_delay: float = 60.0,
        retryable_status_codes: set = None
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.retryable_status_codes = retryable_status_codes or {429, 500, 502, 503, 504}

    def should_retry(self, attempt: int, exception: Exception) -> bool:
        if attempt >= self.max_retries:
            return False

        # Check if exception has status code
        if hasattr(exception, 'status_code'):
            return exception.status_code in self.retryable_status_codes

        # Network errors are retryable
        import requests
        return isinstance(exception, (requests.ConnectionError, requests.Timeout))

    def get_wait_time(self, attempt: int, exception: Exception) -> float:
        # Check for Retry-After header (rate limiting)
        if hasattr(exception, 'retry_after') and exception.retry_after:
            return min(exception.retry_after, self.max_delay)

        # Exponential backoff: base_delay ^ attempt
        wait = min(self.base_delay ** attempt, self.max_delay)
        return wait


class RetryExecutor:
    """Execute operations with retry logic."""

    def __init__(self, strategy: RetryStrategy):
        self.strategy = strategy

    def execute(self, operation: Callable[[], T]) -> T:
        """
        Execute operation with retries.

        Args:
            operation: Callable that returns result or raises exception

        Returns:
            Operation result

        Raises:
            Last exception if all retries exhausted
        """
        attempt = 0
        last_exception = None

        while attempt < self.strategy.max_retries:
            try:
                return operation()
            except Exception as e:
                last_exception = e

                if not self.strategy.should_retry(attempt, e):
                    logger.error(f"Non-retryable error: {e}")
                    raise

                wait_time = self.strategy.get_wait_time(attempt, e)
                logger.warning(
                    f"Attempt {attempt + 1} failed: {e}. "
                    f"Retrying in {wait_time}s..."
                )
                time.sleep(wait_time)
                attempt += 1

        raise last_exception or Exception("Max retries exceeded")
