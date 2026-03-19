"""
Authentication strategies for HTTP clients.

Supports different auth mechanisms:
- API Key (header-based)
- Bearer Token (OAuth-style)
- Service Key (payload-based)
"""

from abc import ABC, abstractmethod
from typing import Dict


class AuthStrategy(ABC):
    """Abstract base class for authentication strategies."""

    @abstractmethod
    def get_headers(self) -> Dict[str, str]:
        """Return authentication headers."""
        pass

    @abstractmethod
    def is_valid(self) -> bool:
        """Check if credentials are valid."""
        pass


class APIKeyAuth(AuthStrategy):
    """
    API Key authentication (Claude Analytics style).

    Adds API key to request headers.
    """

    def __init__(self, api_key: str, header_name: str = "x-api-key"):
        self.api_key = api_key
        self.header_name = header_name

    def get_headers(self) -> Dict[str, str]:
        return {
            self.header_name: self.api_key,
            "Content-Type": "application/json"
        }

    def is_valid(self) -> bool:
        return bool(self.api_key)


class BearerTokenAuth(AuthStrategy):
    """
    Bearer token authentication (GitHub style).

    Adds Authorization: Bearer <token> header.
    """

    def __init__(self, token: str):
        self.token = token

    def get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json"
        }

    def is_valid(self) -> bool:
        return bool(self.token)


class ServiceKeyAuth(AuthStrategy):
    """
    Service key in payload authentication (Windsurf style).

    Injects service key into request payload instead of headers.
    """

    def __init__(self, service_key: str):
        self.service_key = service_key

    def get_headers(self) -> Dict[str, str]:
        return {"Content-Type": "application/json"}

    def inject_credentials(self, payload: Dict) -> Dict:
        """Inject service key into request payload."""
        payload["service_key"] = self.service_key
        return payload

    def is_valid(self) -> bool:
        return bool(self.service_key)


class AzureADCertAuth(AuthStrategy):
    """
    Azure AD Certificate-based authentication (Microsoft 365 style).

    Uses MSAL (Microsoft Authentication Library) to acquire tokens via
    certificate credentials for app-only authentication with Microsoft Graph API.

    Automatically handles token acquisition and refresh.
    """

    def __init__(self, tenant_id: str, client_id: str, cert_thumbprint: str, cert_path: str):
        """
        Initialize Azure AD certificate authentication.

        Args:
            tenant_id: Azure AD tenant ID
            client_id: Application (client) ID from Azure App Registration
            cert_thumbprint: SHA-1 thumbprint of the certificate (without colons)
            cert_path: Path to private key PEM file
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.cert_thumbprint = cert_thumbprint
        self.cert_path = cert_path
        self._token = None
        self._token_expiry = None

        # Lazy import to avoid hard dependency
        try:
            import msal
            self._msal = msal
        except ImportError:
            raise ImportError(
                "msal package required for certificate auth. "
                "Install with: pip install msal"
            )

        # Validate certificate exists
        import os
        if not os.path.exists(cert_path):
            raise FileNotFoundError(f"Certificate file not found: {cert_path}")

        # Read private key
        with open(cert_path, 'r') as f:
            self._private_key = f.read()

        # Initialize MSAL confidential client
        self._app = self._msal.ConfidentialClientApplication(
            client_id=self.client_id,
            authority=f"https://login.microsoftonline.com/{self.tenant_id}",
            client_credential={
                "thumbprint": self.cert_thumbprint,
                "private_key": self._private_key
            }
        )

    def _acquire_token(self) -> str:
        """Acquire access token using certificate credentials."""
        result = self._app.acquire_token_for_client(
            scopes=["https://graph.microsoft.com/.default"]
        )

        if "access_token" in result:
            self._token = result["access_token"]
            # Token expires in 'expires_in' seconds (typically 3600 = 1 hour)
            expires_in = result.get("expires_in", 3600)

            import time
            self._token_expiry = time.time() + expires_in

            return self._token
        else:
            error = result.get("error", "unknown")
            error_desc = result.get("error_description", "No description")
            raise RuntimeError(
                f"Failed to acquire token: {error}\n{error_desc}"
            )

    def _is_token_expired(self) -> bool:
        """Check if current token is expired or expiring soon (within 5 minutes)."""
        if self._token is None or self._token_expiry is None:
            return True

        import time
        # Refresh if expiring within 5 minutes
        buffer_seconds = 300
        return time.time() >= (self._token_expiry - buffer_seconds)

    def get_headers(self) -> Dict[str, str]:
        """Return authentication headers with valid access token."""
        if self._is_token_expired():
            self._acquire_token()

        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json"
        }

    def is_valid(self) -> bool:
        """Check if credentials are valid by attempting token acquisition."""
        try:
            self._acquire_token()
            return True
        except Exception:
            return False
