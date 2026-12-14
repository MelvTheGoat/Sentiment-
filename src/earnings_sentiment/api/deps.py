"""Shared request dependencies."""

from collections.abc import Iterator

from sqlalchemy.orm import Session

from earnings_sentiment.db.session import get_sessionmaker


def get_session() -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
