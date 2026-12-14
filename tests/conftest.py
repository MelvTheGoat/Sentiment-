import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Base


@pytest.fixture
def session():
    """A fresh in-memory database for each test."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
