"""Bounded Yahoo OAuth and read-only Fantasy Sports transport."""

import base64
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

AUTH_URL = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
API_URL = "https://fantasysports.yahooapis.com/fantasy/v2/"
MAX_BYTES = 5 * 1024 * 1024


class YahooError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read(request, *, token_request=False):
    try:
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        if error.code == 429:
            raise YahooError("Yahoo rate limit reached. Try again later.", 429) from None
        if token_request and error.code in (400, 401):
            try:
                reason = json.loads(error.read(4096)).get("error")
            except (ValueError, AttributeError):
                reason = None
            if reason == "invalid_grant":
                raise YahooError("Yahoo access expired. Reconnect your account.", 401) from None
            raise YahooError("Yahoo rejected the app credentials or authorization", 403) from None
        if error.code == 401 and "additional_authorization_required" in error.headers.get(
            "WWW-Authenticate", ""
        ):
            raise YahooError("Yahoo Fantasy Sports API access requires app approval", 403) from None
        if error.code == 401:
            raise YahooError("Yahoo access expired. Reconnect your account.", 401) from None
        if error.code == 403:
            raise YahooError(
                "Yahoo denied Fantasy Sports API access. Check app approval and permissions.", 403
            ) from None
        if error.code == 404:
            raise YahooError("Yahoo record was not found", 404) from None
        raise YahooError("Yahoo is temporarily unavailable", 503) from None
    except (URLError, OSError):
        raise YahooError("Yahoo is temporarily unavailable", 503) from None
    if len(raw) > MAX_BYTES:
        raise YahooError("Yahoo returned an oversized response")
    return raw


def authorization_url(settings, state):
    return (
        AUTH_URL
        + "?"
        + urlencode(
            {
                "client_id": settings.yahoo_client_id,
                "redirect_uri": settings.yahoo_redirect_uri,
                "response_type": "code",
                "scope": "fspt-r",
                "state": state,
            }
        )
    )


def exchange(settings, **params):
    credentials = settings.yahoo_client_id + ":" + settings.yahoo_client_secret.get_secret_value()
    body = urlencode({"redirect_uri": settings.yahoo_redirect_uri, **params}).encode()
    request = Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": "Basic " + base64.b64encode(credentials.encode()).decode(),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    try:
        result = json.loads(read(request, token_request=True))
        if not isinstance(result, dict):
            raise ValueError
        access = result["access_token"]
        refresh = result.get("refresh_token")
        expires = result["expires_in"]
        if (
            not isinstance(access, str)
            or not access
            or not isinstance(expires, int)
            or not 0 < expires <= 86400
        ):
            raise ValueError
        if refresh is not None and (not isinstance(refresh, str) or not refresh):
            raise ValueError
        return access, refresh, expires
    except (ValueError, KeyError):
        raise YahooError("Yahoo returned an invalid authorization response") from None


def get(token, path):
    request = Request(
        API_URL + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/xml",
        },
    )
    try:
        root = ElementTree.fromstring(read(request))
    except (ElementTree.ParseError, DefusedXmlException):
        raise YahooError("Yahoo returned invalid XML") from None
    # The namespace is fixed in the documented Fantasy Sports XML response.
    namespace = "{http://fantasysports.yahooapis.com/fantasy/v2/base.rng}"
    if root.tag != namespace + "fantasy_content":
        raise YahooError("Yahoo returned an unexpected response")
    for node in root.iter():
        if node.tag.startswith(namespace):
            node.tag = node.tag[len(namespace) :]
    return root
