"""Sprint 10 offline catalog, routing, durable accounting and observability contracts."""
import pytest
from evaluations.model_runtime.runner import CASES, execute

@pytest.mark.parametrize('case',CASES)
def test_synthetic_model_runtime_scenario(case):
    assert execute(case)['passed']

def test_routed_reservation_survives_restart_and_blocks_overspend(tmp_path, monkeypatch):
    import json
    from decimal import Decimal
    from evaluations.model_runtime.runner import ENV, FakeProvider, Output, catalog, model
    from claims_triage.model_runtime.ledger import BudgetLedger
    from claims_triage.model_runtime.router import ModelRouter, RouteError, Task

    for name, value in ENV.items():
        monkeypatch.setenv(name, value)  # Synthetic gate values; no real SDK client.
    reservation_ids = iter(['restart-original', 'restart-denied'])
    monkeypatch.setattr('claims_triage.model_runtime.router.uuid4', lambda: next(reservation_ids))
    messages = [{'role': 'user', 'content': 'Synthetic restart persistence request'}]
    output_tokens = 100
    input_bound = (len(json.dumps(messages, ensure_ascii=False).encode()) +
                   len(json.dumps(Output.model_json_schema()).encode()) + 4096)
    config = catalog(models=[model(
        input_price_per_million='1',
        output_price_per_million=str((Decimal('80000') - input_bound) / output_tokens),
    )])
    path = tmp_path / 'restart.sqlite3'
    first = BudgetLedger(path, total='.10', legacy_paths=[])
    provider = FakeProvider('unknown_usage')
    router = ModelRouter(config, first, provider)
    assert router.call(Task.POLICY, messages, Output, output_tokens=output_tokens).value == 1
    assert provider.calls == 1
    assert router.last_usage['reserved'] == Decimal('.08')
    before = first.snapshot()
    assert Decimal(before['confirmed_usage']) == 0
    assert Decimal(before['active_reservations']) == Decimal('.08')
    assert Decimal(before['available']) == Decimal('.02')
    assert before['outstanding_count'] == 1

    # BudgetLedger closes each SQLite connection at transaction exit; it has no
    # close() method. Drop both owners, then reopen the same file independently.
    del router, first
    restarted = BudgetLedger(path, total='.10', legacy_paths=[])
    assert restarted.snapshot() == before
    router = ModelRouter(config, restarted, provider)
    with pytest.raises(RouteError) as denied:
        router.call(Task.POLICY, messages, Output, output_tokens=output_tokens)
    assert denied.value.category == 'budget_exhausted'
    assert provider.calls == 1  # Denial happens before any second mock dispatch.
    assert router.last_usage == {}
    assert restarted.snapshot() == before

    # Only now supply known synthetic usage for the previously uncertain call;
    # restarting or denying another request must never refund its liability.
    assert restarted.reconcile('restart-original', '.03')
    final = restarted.snapshot()
    assert Decimal(final['total']) == Decimal('.10')
    assert Decimal(final['confirmed_usage']) == Decimal('.03')
    assert Decimal(final['active_reservations']) == 0
    assert final['outstanding_count'] == 0
    assert Decimal(final['available']) == Decimal('.07')
    assert not final['overrun']
    assert not restarted.frozen()
    assert provider.calls == 1

def test_two_paid_requests_compete_for_final_ten_cents(tmp_path, monkeypatch):
    import json
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal
    from threading import Barrier, Event, Lock
    from types import SimpleNamespace
    from evaluations.model_runtime.runner import ENV, Output, catalog, model
    from claims_triage.model_runtime.ledger import BudgetLedger
    from claims_triage.model_runtime.router import ModelRouter, RouteError, Task

    for name, value in ENV.items():
        monkeypatch.setenv(name, value)  # Synthetic key; only the mock is injected.
    messages = [{'role': 'user', 'content': 'Synthetic budget race'}]
    output_tokens = 100
    input_bound = (len(json.dumps(messages, ensure_ascii=False).encode()) +
                   len(json.dumps(Output.model_json_schema()).encode()) + 4096)
    # Synthetic prices make the router's real maximum-charge calculation exactly .08.
    output_price = (Decimal('80000') - input_bound) / output_tokens
    config = catalog(models=[model(input_price_per_million='1',
                                   output_price_per_million=str(output_price))])
    path = tmp_path / 'race.sqlite3'
    ledger = BudgetLedger(path, total='.10', legacy_paths=[])
    start = Barrier(3)
    entered, denied, finish = Event(), Event(), Event()
    lock = Lock()
    dispatches = []

    class MockProvider:
        def dispatch(self, *args):
            with lock:
                dispatches.append('mock')
            entered.set()
            assert finish.wait(30), 'Test must release mock provider'
            return SimpleNamespace(output_parsed=Output(value=1),
                                   usage=SimpleNamespace(input_tokens=100, output_tokens=20))

    def request():
        # Independent connections/routers compete for the same durable ledger.
        router = ModelRouter(config, BudgetLedger(path, total='.10', legacy_paths=[]),
                             provider=MockProvider())
        start.wait(timeout=10)
        try:
            result = router.call(Task.POLICY, messages, Output, output_tokens=output_tokens)
            assert result.value == 1
            return 'success'
        except RouteError as exc:
            assert exc.category == 'budget_exhausted'
            denied.set()
            return 'denied'

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(request) for _ in range(2)]
        try:
            start.wait(timeout=10)
            assert entered.wait(10), 'One request must reach the mock provider'
            assert denied.wait(10), 'Other request must be denied before dispatch'
            snapshot = ledger.snapshot()  # Observe before winner can reconcile/refund.
            assert Decimal(snapshot['active_reservations']) == Decimal('.08')
            assert Decimal(snapshot['available']) == Decimal('.02')
            assert snapshot['outstanding_count'] == 1
            assert not snapshot['overrun']
            assert dispatches == ['mock']
        finally:
            finish.set()
        assert sorted(f.result(timeout=10) for f in futures) == ['denied', 'success']
    assert dispatches == ['mock']
    assert ledger.snapshot()['outstanding_count'] == 0
