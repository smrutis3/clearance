import pytest

import audit


@pytest.fixture(autouse=True)
def isolated_audit_file(tmp_path, monkeypatch):
    """Tests must not append to the demo's local audit history."""
    path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(audit, "DEFAULT_PATH", path)
    return path
