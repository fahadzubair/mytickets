import pytest

from standsense.store import Store


@pytest.fixture
def store():
    return Store()
