"""Sprint 10 offline catalog, routing, durable accounting and observability contracts."""
import pytest
from evaluations.model_runtime.runner import CASES, execute

@pytest.mark.parametrize('case',CASES)
def test_synthetic_model_runtime_scenario(case):
    assert execute(case)['passed']

# Learner exercise intentionally absent: the exact two simultaneous .08 requests
# competing for the final .10 must be added by the learner. See docs/model_routing_observability.md.
