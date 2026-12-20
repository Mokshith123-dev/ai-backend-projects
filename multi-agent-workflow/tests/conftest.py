import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import WorkflowStore
from app.workflow_engine import WorkflowEngine


@pytest.fixture()
def engine():
    return WorkflowEngine(store=WorkflowStore("sqlite:///:memory:"))


@pytest.fixture()
def client(monkeypatch):
    test_engine = WorkflowEngine(store=WorkflowStore("sqlite:///:memory:"))
    monkeypatch.setattr(main, "engine", test_engine)
    return TestClient(main.app)
