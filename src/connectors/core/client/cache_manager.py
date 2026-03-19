"""
HTTP Response Cache Manager for offline debugging.

Saves raw HTTP responses to disk when DEBUG_MODE is enabled,
allowing offline analysis without hitting provider APIs repeatedly.

Usage:
    # Enable via env var
    export ETL_DEBUG_MODE=1
    export ETL_CACHE_DIR=./cache  # optional, default: ./cache

    # CLI will automatically use cached responses if available
    python -m etl.cli sync --start-date 2026-01-01
"""

import os
import json
import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class CacheManager:
    """
    Manages caching of raw HTTP responses for offline debugging.

    Cache structure:
        {cache_dir}/{provider_name}/{endpoint_hash}/{timestamp}_{status}.json

    Example:
        cache/claude/a3f2e1b4/20260216_143022_200.json
    """

    def __init__(
        self,
        cache_dir: Optional[str] = None,
        provider_name: str = "default",
        enabled: Optional[bool] = None
    ):
        """
        Initialize cache manager.

        Args:
            cache_dir: Cache directory path (default: ./cache or from ETL_CACHE_DIR env)
            provider_name: Provider name for cache organization
            enabled: Enable caching (default: from ETL_DEBUG_MODE env or False)
        """
        # Determine if caching is enabled
        if enabled is None:
            enabled = os.getenv('ETL_DEBUG_MODE', '0').lower() in ('1', 'true', 'yes')
        self.enabled = enabled

        # Setup cache directory
        if cache_dir is None:
            cache_dir = os.getenv('ETL_CACHE_DIR', './cache')

        self.cache_dir = Path(cache_dir) / provider_name
        self.provider_name = provider_name

        if self.enabled:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"🔧 Debug cache enabled: {self.cache_dir}")

    def _make_cache_key(self, method: str, url: str, params: Optional[Dict] = None) -> str:
        """Generate cache key from request parameters."""
        # Combine method, url, and sorted params
        key_parts = [method, url]
        if params:
            # Sort params for consistent hashing
            sorted_params = sorted(params.items())
            key_parts.append(json.dumps(sorted_params, sort_keys=True))

        key_string = "|".join(key_parts)
        return hashlib.sha256(key_string.encode()).hexdigest()[:12]

    def _get_cache_path(self, cache_key: str, timestamp: Optional[str] = None) -> Path:
        """Get cache file path for a given key."""
        cache_subdir = self.cache_dir / cache_key
        cache_subdir.mkdir(parents=True, exist_ok=True)

        if timestamp:
            return cache_subdir / f"{timestamp}.json"

        # Find latest cache file
        cache_files = sorted(cache_subdir.glob("*.json"), reverse=True)
        return cache_files[0] if cache_files else None

    def get(
        self,
        method: str,
        url: str,
        params: Optional[Dict] = None,
        use_latest: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached response if available.

        Args:
            method: HTTP method
            url: Request URL
            params: Query parameters
            use_latest: Use latest cached response (default: True)

        Returns:
            Cached response dict or None if not found
        """
        if not self.enabled:
            return None

        cache_key = self._make_cache_key(method, url, params)
        cache_path = self._get_cache_path(cache_key)

        if cache_path and cache_path.exists():
            try:
                with open(cache_path, 'r') as f:
                    cached_data = json.load(f)

                logger.info(f"✅ Cache HIT: {cache_path.name}")
                return cached_data.get('response')
            except Exception as e:
                logger.warning(f"Failed to read cache {cache_path}: {e}")
                return None

        logger.debug(f"Cache MISS: {method} {url}")
        return None

    def put(
        self,
        method: str,
        url: str,
        params: Optional[Dict],
        response: Dict[str, Any],
        status_code: int = 200
    ):
        """
        Save response to cache.

        Args:
            method: HTTP method
            url: Request URL
            params: Query parameters
            response: Response data to cache
            status_code: HTTP status code
        """
        if not self.enabled:
            return

        cache_key = self._make_cache_key(method, url, params)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        cache_path = self._get_cache_path(cache_key, f"{timestamp}_{status_code}")

        cache_data = {
            'metadata': {
                'method': method,
                'url': url,
                'params': params,
                'status_code': status_code,
                'cached_at': datetime.now().isoformat(),
                'provider': self.provider_name
            },
            'response': response
        }

        try:
            with open(cache_path, 'w') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)

            logger.info(f"💾 Cached response: {cache_path.name}")
        except Exception as e:
            logger.warning(f"Failed to cache response: {e}")

    def clear_cache(self, cache_key: Optional[str] = None):
        """
        Clear cached responses.

        Args:
            cache_key: Specific cache key to clear (default: clear all)
        """
        if cache_key:
            cache_path = self.cache_dir / cache_key
            if cache_path.exists():
                files_count = len(list(cache_path.glob("*.json")))
                for file in cache_path.glob("*.json"):
                    file.unlink()
                cache_path.rmdir()
                logger.info(f"🗑️  Cleared {files_count} cached file(s) for key: {cache_key[:8]}...")
            else:
                logger.debug(f"Cache key not found: {cache_key}")
        else:
            # Clear all cache
            if self.cache_dir.exists():
                total_files = 0
                for cache_subdir in self.cache_dir.iterdir():
                    if cache_subdir.is_dir():
                        for file in cache_subdir.glob("*.json"):
                            file.unlink()
                            total_files += 1
                        cache_subdir.rmdir()
                logger.info(f"🗑️  Cleared all cache in {self.cache_dir} ({total_files} files)")

    def list_cache(self) -> Dict[str, Any]:
        """
        List cached responses with metadata.

        Returns:
            Dict with cache statistics and file list
        """
        if not self.cache_dir.exists():
            return {'total_files': 0, 'cache_size_mb': 0, 'files': []}

        cache_files = []
        total_size = 0

        for cache_subdir in self.cache_dir.iterdir():
            if cache_subdir.is_dir():
                for cache_file in cache_subdir.glob("*.json"):
                    file_size = cache_file.stat().st_size
                    total_size += file_size

                    # Try to read metadata
                    try:
                        with open(cache_file, 'r') as f:
                            data = json.load(f)
                            metadata = data.get('metadata', {})
                    except:
                        metadata = {}

                    cache_files.append({
                        'file': str(cache_file.relative_to(self.cache_dir)),
                        'size_kb': file_size / 1024,
                        'cached_at': metadata.get('cached_at'),
                        'url': metadata.get('url'),
                        'status_code': metadata.get('status_code')
                    })

        return {
            'total_files': len(cache_files),
            'cache_size_mb': total_size / (1024 * 1024),
            'files': sorted(cache_files, key=lambda x: x.get('cached_at', ''), reverse=True)
        }
