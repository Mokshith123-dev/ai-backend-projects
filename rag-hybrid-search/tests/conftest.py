import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import DocumentStore


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(load_samples=True))


@pytest.fixture()
def empty_client() -> TestClient:
    return TestClient(create_app(load_samples=False))


@pytest.fixture()
def store() -> DocumentStore:
    s = DocumentStore()
    s.load_sample_docs()
    return s
