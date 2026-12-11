"""Client of the my.panda.ie portal API.

Signs in the way the portal's web app does (Azure AD B2C, authorization code with PKCE) with the
account's own email and password, and then only reads: every call to Panda's API is a GET. The
only POSTs go to Microsoft's sign-in (submitting the credentials and exchanging the code).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import aiohttp

from ..base import ProviderAuthError, ProviderError
from .parse import unwrap

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=30)
EXPIRY_MARGIN = 300  # seconds: a token this close to expiring is renewed first

# Public values of the my.panda.ie web app itself (what any browser receives), not secrets.
B2C_BASE = "https://PandaGateway.b2clogin.com/PandaGateway.onmicrosoft.com"
B2C_POLICY = "B2C_1_BDD_singing_sign_up_dev"  # sic: the name of Panda's sign-in policy
CLIENT_ID = "65362d56-6131-4630-8d93-91544097b425"
REDIRECT_URI = "https://my.panda.ie/"
ORIGIN = "https://my.panda.ie"
SCOPE = "openid offline_access https://PandaGateway.onmicrosoft.com/api/User"
API_BASE = "https://pandagateway.azurewebsites.net/api/domestic/Account"

def _expiry(token: str) -> float:
    """When the JWT expires (its `exp`), or in an hour if it cannot be read."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return float(claims["exp"])
    except (IndexError, KeyError, TypeError, ValueError):
        return time.time() + 3600

class PandaClient:
    """One Panda account."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str,
                 login_session: aiohttp.ClientSession | None = None) -> None:
        """`login_session`: one with its own cookie jar for Microsoft's sign-in (a temporary one if not given)."""
        self._session = session
        self._login_session = login_session
        self._email = email
        self._password = password
        self._token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    async def login(self) -> None:
        """Signs in and keeps the session token. Raises ProviderAuthError if the credentials are refused."""
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        base = f"{B2C_BASE}/{B2C_POLICY}"
        # Microsoft's sign-in keeps its state in cookies: each sign-in starts with none. They must go back unquoted.
        if self._login_session is not None:
            self._login_session.cookie_jar.clear()
            await self._sign_in(self._login_session, base, verifier, challenge)
        else:
            async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(quote_cookie=False), timeout=TIMEOUT) as http:
                await self._sign_in(http, base, verifier, challenge)

    async def _sign_in(self, http: aiohttp.ClientSession, base: str, verifier: str, challenge: str) -> None:
        try:
            async with http.get(f"{base}/oauth2/v2.0/authorize", timeout=TIMEOUT, params={
                    "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code", "scope": SCOPE,
                    "response_mode": "fragment", "code_challenge": challenge, "code_challenge_method": "S256",
                    "state": secrets.token_urlsafe(16), "nonce": secrets.token_urlsafe(16)}) as r:
                page = await r.text()
                status = r.status
            match = re.search(r"var SETTINGS\s*=\s*(\{.*?\});", page, re.S)
            if status != 200 or not match:
                raise ProviderError(f"sign-in page: HTTP {status}, without its settings (did Panda change its sign-in?)")
            settings = json.loads(match.group(1))
            csrf, tx = settings.get("csrf"), settings.get("transId")
            if not csrf or not tx:
                raise ProviderError("sign-in page without csrf/transId")

            async with http.post(f"{base}/SelfAsserted", timeout=TIMEOUT, params={"tx": tx, "p": B2C_POLICY},
                                 data={"request_type": "RESPONSE", "email": self._email, "password": self._password},
                                 headers={"X-CSRF-TOKEN": csrf, "X-Requested-With": "XMLHttpRequest"}) as r:
                try:
                    answer = json.loads(await r.text())
                except ValueError:
                    answer = {}
            if str(answer.get("status")) != "200":
                _LOGGER.warning("Panda sign-in refused (HTTP %s, status %s): %s", r.status, answer.get("status"), answer.get("message"))
                raise ProviderAuthError(str(answer.get("message") or "email or password not accepted"))

            async with http.get(f"{base}/api/CombinedSigninAndSignup/confirmed", timeout=TIMEOUT,
                                params={"rememberMe": "false", "csrf_token": csrf, "tx": tx, "p": B2C_POLICY},
                                allow_redirects=False) as r:
                location = r.headers.get("Location", "")
                status = r.status
            code = parse_qs(urlparse(location).fragment).get("code", [None])[0]
            if not code:
                raise ProviderError(f"sign-in confirmation: HTTP {status}, no code (a second sign-in step may have been added)")

            async with http.post(f"{base}/oauth2/v2.0/token", timeout=TIMEOUT, headers={"Origin": ORIGIN}, data={
                    "grant_type": "authorization_code", "client_id": CLIENT_ID, "code": code,
                    "redirect_uri": REDIRECT_URI, "code_verifier": verifier, "scope": SCOPE}) as r:
                status = r.status
                tokens = await r.json(content_type=None) if status == 200 else {}
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise ProviderError(f"sign-in: {exc}") from exc
        token = (tokens or {}).get("id_token")
        if not token:
            raise ProviderError(f"token exchange: HTTP {status}, no token")
        self._token, self._expires = token, _expiry(token)

    async def _ensure(self) -> str:
        async with self._lock:
            if self._token is None or time.time() > self._expires - EXPIRY_MARGIN:
                await self.login()
            assert self._token is not None
            return self._token

    async def get(self, endpoint: str) -> Any:
        """GET of an endpoint under domestic/Account, unwrapped; signs in again once if the session has expired."""
        url = f"{API_BASE}/{endpoint}" if endpoint else API_BASE
        for attempt in (1, 2):
            token = await self._ensure()
            try:
                async with self._session.get(url, headers={"Authorization": f"Bearer {token}", "Origin": ORIGIN},
                                             timeout=TIMEOUT) as r:
                    if r.status == 401 and attempt == 1:
                        self._token = None
                        continue
                    if r.status != 200:
                        raise ProviderError(f"{endpoint or 'account'}: HTTP {r.status}")
                    body = await r.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
                raise ProviderError(f"{endpoint or 'account'}: {exc}") from exc
            return unwrap(body)
        raise ProviderAuthError("the session was refused after signing in again")
