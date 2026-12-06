from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.llm import LLMError, NullProvider
from copilot.loader import load_dataset
from copilot.policy import PolicyBook
from copilot.settings import Settings
from copilot.store import Store

ROOT = Path(__file__).resolve().parent.parent / "kettlewick"


class FakeProvider:
    """A mock model. `reply` is a string, a callable(system, user), or an Exception to raise."""
    enabled = True
    name = "fake"

    def __init__(self, reply="ok"):
        self.reply, self.calls = reply, []

    def complete(self, system, user):
        self.calls.append((system, user))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply(system, user) if callable(self.reply) else self.reply


@pytest.fixture(scope="session")
def dataset():
    return load_dataset(ROOT)


@pytest.fixture(scope="session")
def store(dataset):
    return Store(dataset)


@pytest.fixture(scope="session")
def policies(dataset):
    return PolicyBook(dataset.policies)


@pytest.fixture
def make_client():
    def make(provider=None):
        app = create_app(Settings(data_dir=ROOT, llm_provider="none"), provider or NullProvider())
        return TestClient(app)
    return make


@pytest.fixture
def client(make_client):
    return make_client()
