import pytest
from datetime import datetime, timezone


@pytest.fixture
def t0():
    return datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def t1():
    return datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def t2():
    return datetime(2026, 1, 1, 11, 0, tzinfo=timezone.utc)


@pytest.fixture
def t3():
    return datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
