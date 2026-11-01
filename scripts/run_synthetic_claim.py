"""Offline fixture walkthrough. Main guard is required by the spawned PDF parser."""
import json
from pathlib import Path
from claims_triage.schemas import Claim
from claims_triage.supervisor import triage


def main():
    root = Path(__file__).resolve().parents[1]
    claim = Claim(**json.loads((root / 'data/travel/complete_claim.json').read_text()))
    response = triage(claim)
    document = response.agent_results[0]
    assert all(e.extraction_status == 'completed' for e in document.document_evidence)
    assert response.decision == 'not_made'
    assert response.routing == 'human_review_required'
    output = root / 'docs/example_document_evidence.json'
    output.write_text(json.dumps(document.model_dump(mode='json'), indent=2) + '\n')
    for evidence in document.document_evidence:
        print(evidence.document_id, evidence.parse_status, evidence.extraction_status,
              [str(a.value) + ' ' + a.currency for a in evidence.facts.amounts])
    print('Routing:', response.routing, '| Decision:', response.decision)
    print('Example written:', output)


if __name__ == '__main__':
    main()
