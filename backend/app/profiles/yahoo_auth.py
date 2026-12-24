"""OAuth authorization, browser-bound state, and encrypted credential lifecycle."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.imports.service import utc
from app.profiles.models import Platform, PlatformAccount
from app.profiles.yahoo_models import YahooAuthorization, YahooConnection
from app.providers import yahoo, yahoo_league
from app.providers.yahoo import YahooError

CALLBACK = "/api/v1/profiles/yahoo/callback"
STATE_COOKIE = "rosteriq_yahoo_state"
STATE_SECONDS = 600


def configuration():
    settings = get_settings()
    try:
        redirect = urlsplit(settings.yahoo_redirect_uri)
        valid_uri = (
            redirect.path == CALLBACK
            and not redirect.query
            and not redirect.fragment
            and redirect.hostname
            and not redirect.username
            and not redirect.password
            and (
                redirect.scheme == "https"
                or redirect.scheme == "http"
                and redirect.hostname in ("localhost", "127.0.0.1", "::1")
            )
        )
        if not (
            settings.yahoo_client_id
            and settings.yahoo_client_secret.get_secret_value()
            and valid_uri
        ):
            raise ValueError
        cipher = Fernet(settings.yahoo_token_key.get_secret_value().encode())
    except ValueError:
        raise YahooError(
            "Configure an approved Yahoo app, callback URI and token encryption key", 503
        ) from None
    return settings, cipher


def configured():
    try:
        configuration()
        return True
    except YahooError:
        return False


def state_digest(state):
    return hashlib.sha256(state.encode()).hexdigest()


def begin(session):
    settings, _ = configuration()
    now = datetime.now(UTC)
    state = secrets.token_urlsafe(32)
    session.execute(delete(YahooAuthorization).where(YahooAuthorization.expires_at <= now))
    session.add(
        YahooAuthorization(
            state_digest=state_digest(state), expires_at=now + timedelta(seconds=STATE_SECONDS)
        )
    )
    session.commit()
    return (
        yahoo.authorization_url(settings, state),
        state,
        settings.yahoo_redirect_uri.startswith("https://"),
    )


def consume_state(session, state, cookie):
    if (
        not state
        or not cookie
        or len(state) != 43
        or not hmac.compare_digest(state.encode(), cookie.encode())
    ):
        raise YahooError("Invalid Yahoo authorization state. Start again.", 400)
    attempt = session.get(YahooAuthorization, state_digest(state), with_for_update=True)
    if attempt is None:
        raise YahooError("Yahoo authorization has expired. Start again.", 400)
    expires = utc(attempt.expires_at)
    session.delete(attempt)
    session.commit()  # Single-use even if token exchange fails.
    if expires <= datetime.now(UTC):
        raise YahooError("Yahoo authorization has expired. Start again.", 400)


def encode(cipher, value):
    return cipher.encrypt(value.encode()).decode()


def decode(cipher, value):
    try:
        return cipher.decrypt(value.encode()).decode()
    except (InvalidToken, ValueError, AttributeError):
        raise YahooError(
            "Yahoo credentials cannot be decrypted. Check the encryption key or reconnect.", 401
        ) from None


def complete(session, code):
    settings, cipher = configuration()
    access, refresh, expires = yahoo.exchange(settings, grant_type="authorization_code", code=code)
    if not refresh:
        raise YahooError("Yahoo did not provide refresh access. Reconnect your account.", 403)
    guid = yahoo_league.account(yahoo.get(access, "users;use_login=1"))
    account = session.scalar(
        select(PlatformAccount)
        .where(
            PlatformAccount.platform == Platform.YAHOO, PlatformAccount.external_account_id == guid
        )
        .with_for_update()
    )
    if account is None:
        account = PlatformAccount(
            platform=Platform.YAHOO, external_account_id=guid, display_name="Yahoo account"
        )
        session.add(account)
        session.flush()
    connection = session.get(YahooConnection, account.id, with_for_update=True)
    if connection is None:
        connection = YahooConnection(account_id=account.id)
        session.add(connection)
    connection.access_token = encode(cipher, access)
    connection.refresh_token = encode(cipher, refresh)
    connection.expires_at = datetime.now(UTC) + timedelta(seconds=expires)
    connection.needs_reauth = False
    session.commit()


def account_connection(session, account_id, lock=False):
    account = session.get(PlatformAccount, account_id)
    if account is None or account.platform != Platform.YAHOO:
        raise YahooError("Yahoo account was not found", 404)
    connection = session.get(YahooConnection, account_id, with_for_update=lock)
    if connection is None or connection.needs_reauth:
        raise YahooError("Connect or reconnect your Yahoo account", 401)
    return account, connection


def mark_expired(session, connection):
    connection.needs_reauth = True
    connection.access_token = None
    connection.refresh_token = None
    session.commit()


def access_token(session, account_id, rejected_token=None):
    settings, cipher = configuration()
    _, connection = account_connection(session, account_id, lock=True)
    try:
        access = decode(cipher, connection.access_token)
        refresh = decode(cipher, connection.refresh_token)
    except YahooError:
        session.rollback()
        raise
    # Lock the token row while rotating refresh credentials. If another request
    # refreshed an access token already, reuse it after a provider rejection.
    if (
        utc(connection.expires_at) > datetime.now(UTC) + timedelta(seconds=60)
        and access != rejected_token
    ):
        session.commit()
        return access
    try:
        access, replacement, expires = yahoo.exchange(
            settings, grant_type="refresh_token", refresh_token=refresh
        )
    except YahooError as error:
        if error.status == 401:
            mark_expired(session, connection)
        else:
            session.rollback()
        raise
    connection.access_token = encode(cipher, access)
    connection.refresh_token = encode(cipher, replacement or refresh)
    connection.expires_at = datetime.now(UTC) + timedelta(seconds=expires)
    session.commit()
    return access


def client(session, account_id):
    account, _ = account_connection(session, account_id)
    guid = account.external_account_id
    token = access_token(session, account_id)

    def get(path):
        nonlocal token
        try:
            return yahoo.get(token, path)
        except YahooError as error:
            if error.status != 401:
                raise
        token = access_token(session, account_id, rejected_token=token)
        try:
            return yahoo.get(token, path)
        except YahooError as error:
            if error.status == 401:
                _, connection = account_connection(session, account_id, lock=True)
                cipher = configuration()[1]
                if decode(cipher, connection.access_token) == token:
                    mark_expired(session, connection)
                else:
                    session.rollback()
            raise

    return guid, get


def status(session):
    accounts = session.execute(
        select(PlatformAccount, YahooConnection)
        .join(YahooConnection, YahooConnection.account_id == PlatformAccount.id)
        .where(PlatformAccount.platform == Platform.YAHOO)
    ).all()
    return {
        "configured": configured(),
        "connections": [
            {
                "account_id": str(account.id),
                "display_name": account.display_name,
                "status": "reconnect_required" if connection.needs_reauth else "connected",
            }
            for account, connection in accounts
        ],
    }


def disconnect(session, account_id):
    connection = session.get(YahooConnection, account_id, with_for_update=True)
    if connection is not None:
        session.delete(connection)
        session.commit()
