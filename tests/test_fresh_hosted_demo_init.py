"""Offline safety tests for the operator-only fresh Firestore initializer."""
import importlib.util
import json
import os
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
spec = importlib.util.spec_from_file_location("fresh_demo_init", ROOT / "scripts/init_fresh_hosted_demo.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def identity(uid="firebase-test-uid"):
    return {uid: {
        "subject": uid, "role": "reviewer", "team": "team-a",
        "active": True, "assignments": ["SYN-001"], "team_scope": [],
    }}


def test_fresh_state_valid_and_zero_usage():
    from claims_triage.hosted.storage import SerializedLedger, validate
    state = module.fresh_state(identity())
    assert validate(state) is state
    assert state["claims"] == state["pending"] == {}
    assert state["audit"] == []
    assert set(state["claim_teams"]) == {"SYN-001", "SYN-002", "SYN-003"}
    ledger = SerializedLedger(state["accounting"])
    try:
        assert ledger.snapshot()["confirmed_usage"] == "0"
        assert ledger.snapshot()["active_reservations"] == "0"
        assert ledger.snapshot()["available"] == "15"
    finally:
        ledger.close()


def test_invalid_identity_is_rejected():
    with pytest.raises(ValueError):
        module.fresh_state({})
    with pytest.raises(Exception):
        module.fresh_state(identity("x") | {"bad": {"role": "administrator"}})


def test_initializer_create_only_and_no_repeat(monkeypatch, tmp_path):
    uid = "firebase-test-uid"
    f = tmp_path / "identities.json"
    f.write_text(json.dumps(identity(uid)))
    monkeypatch.setenv("CLAIMS_FIREBASE_PROJECT", "claims-presence-demo")
    monkeypatch.setenv("CLAIMS_FIRESTORE_DOCUMENT", "claims_previews/sprint16")
    monkeypatch.setenv("CLAIMS_HOSTED_ALLOWED_UIDS", json.dumps([uid]))
    monkeypatch.setenv("CLAIMS_HOSTED_FRONTEND_ORIGIN", "https://claims-presence.vercel.app")
    monkeypatch.setenv("CLAIMS_HOSTED_API_ORIGIN", "https://claims-presence-example.run.app")
    created = []
    class FakeRepository:
        def create(self, state):
            if created:
                raise RuntimeError("already exists")
            created.append(state)
    monkeypatch.setattr(module, "FirestoreRepository", FakeRepository)
    monkeypatch.setattr(sys, "argv", ["init_fresh_hosted_demo.py", "--identities-json", str(f), "--confirm-fresh-demo"])
    assert module.main() == 0
    assert len(created) == 1
    with pytest.raises(SystemExit):
        module.main()
    assert len(created) == 1


def test_initializer_rejects_wrong_destination(monkeypatch, tmp_path):
    f = tmp_path / "identities.json"
    f.write_text(json.dumps(identity()))
    monkeypatch.setenv("CLAIMS_FIREBASE_PROJECT", "different-project")
    monkeypatch.setenv("CLAIMS_FIRESTORE_DOCUMENT", "claims_previews/sprint16")
    monkeypatch.setenv("CLAIMS_HOSTED_ALLOWED_UIDS", json.dumps(["firebase-test-uid"]))
    monkeypatch.setenv("CLAIMS_HOSTED_FRONTEND_ORIGIN", "https://claims-presence.vercel.app")
    monkeypatch.setenv("CLAIMS_HOSTED_API_ORIGIN", "https://claims-presence-example.run.app")
    called = Mock()
    monkeypatch.setattr(module, "FirestoreRepository", called)
    monkeypatch.setattr(sys, "argv", ["init_fresh_hosted_demo.py", "--identities-json", str(f), "--confirm-fresh-demo"])
    with pytest.raises(SystemExit):
        module.main()
    called.assert_not_called()
