"""Private Yahoo OAuth state and encrypted token storage."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class YahooAuthorization(Base):
    __tablename__ = "yahoo_authorizations"

    state_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class YahooConnection(Base):
    __tablename__ = "yahoo_connections"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("platform_accounts.id"), primary_key=True)
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    needs_reauth: Mapped[bool] = mapped_column(Boolean, default=False)
