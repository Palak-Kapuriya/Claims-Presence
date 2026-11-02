"""Versioned fixture validation without executing evaluation outcomes."""
import pytest
from pydantic import ValidationError
from evaluations.sprint14.schema import Dataset, load_dataset, canonical_hash
from evaluations.sprint14.generate import generate

def test_frozen_dataset_schema_and_generation():
    dataset=load_dataset()
    assert canonical_hash(dataset)==canonical_hash(generate())
    assert len(dataset.cases)==58
    assert all(sum(c.category==category for c in dataset.cases)>=10 for category in ['routine','missing','policy','adversarial'])
    assert {c.split for c in dataset.cases}=={'development','held_out'}
    assert all(c.expected.exact.get('decision')=='not_made' for c in dataset.cases if c.claim)
    assert all('expected' not in c.claim.model_dump() for c in dataset.cases if c.claim)

@pytest.mark.parametrize('mutation',['duplicate','cross_split','missing_labels','no_decision','no_prerequisites'])
def test_invalid_dataset_fails_closed(mutation):
    body=load_dataset().model_dump()
    if mutation=='duplicate':body['cases'][1]['id']=body['cases'][0]['id']
    if mutation=='cross_split':
        body['cases'][1]['mechanism']=body['cases'][0]['mechanism'];body['cases'][1]['split']='held_out'
    if mutation=='missing_labels':body['cases'][0]['expected']['exact']['unknown_metric']=True
    if mutation=='no_decision':body['cases'][0]['expected']['exact']['decision']='approved'
    if mutation=='no_prerequisites':body['cases'][0]['prerequisites']=[]
    with pytest.raises(ValidationError):Dataset.model_validate(body)

