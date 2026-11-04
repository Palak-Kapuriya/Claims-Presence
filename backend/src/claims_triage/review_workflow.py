"""Bounded process-local demo state. Authentication is enforced by the API; no persistence claims."""
from collections import OrderedDict
from threading import RLock
from contextlib import contextmanager
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from claims_triage.agents.review import HumanReviewBrief

State = Literal['awaiting_review','in_review','needs_more_information','review_recorded']
class ReviewUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid',str_strip_whitespace=True)
    status: State
    notes: str = Field(default='',max_length=2000)
    answered_question_ids: list[str] = Field(default_factory=list,max_length=20)
    acknowledged_evidence_refs: list[str] = Field(default_factory=list,max_length=100)

class ReviewProgress(ReviewUpdate):
    claim_id: str
    storage: Literal['bounded_in_memory_demo_lost_on_restart','durable_firestore_preview'] = 'bounded_in_memory_demo_lost_on_restart'
    reviewer_identity: str = Field(default='not_authenticated', max_length=100)
    decision: Literal['not_made'] = 'not_made'
    human_review_required: Literal[True] = True

class DemoStore:
    def __init__(self,capacity=100):
        self.capacity=capacity; self.items=OrderedDict(); self.lock=RLock(); self.pending=set()
    @contextmanager
    def intake(self, claim_id):
        """Reserve a demo identity before work; release on cancellation/failure too."""
        with self.lock:
            if claim_id in self.items or claim_id in self.pending:
                raise ValueError('claim_id_already_registered')
            self.pending.add(claim_id)
        try:
            yield
        finally:
            with self.lock:
                self.pending.discard(claim_id)
    def put(self,brief: HumanReviewBrief):
        with self.lock:
            if brief.claim_id in self.items:
                raise ValueError('claim_id_already_registered')
            self.items[brief.claim_id]=(brief.model_copy(deep=True),ReviewProgress(claim_id=brief.claim_id,status='awaiting_review'))
            while len(self.items)>self.capacity: self.items.popitem(last=False)
    def read(self,claim_id):
        with self.lock:
            brief,progress=self.items[claim_id]
            return brief.model_copy(deep=True),progress.model_copy(deep=True)
    def update_with_previous(self, claim_id, update, actor):
        """Return the actual transition under the same lock as the mutation."""
        with self.lock:
            previous = self.items[claim_id][1].status
            return previous, self.update(claim_id, update, actor=actor)
    def update(self,claim_id,update,actor="not_authenticated"):
        with self.lock:
            brief,old=self.items[claim_id]
            allowed={'awaiting_review':{'in_review'},'in_review':{'in_review','needs_more_information','review_recorded'},'needs_more_information':{'needs_more_information','in_review'},'review_recorded':set()}
            if update.status not in allowed[old.status]: raise ValueError('invalid_review_transition')
            if not set(update.answered_question_ids)<={q.id for q in brief.reviewer_questions}: raise ValueError('unknown_question_reference')
            if not set(update.acknowledged_evidence_refs)<={r.ref for r in brief.provenance}: raise ValueError('unknown_evidence_reference')
            if len(set(update.answered_question_ids))!=len(update.answered_question_ids) or len(set(update.acknowledged_evidence_refs))!=len(update.acknowledged_evidence_refs): raise ValueError('duplicate_reference')
            progress=ReviewProgress(claim_id=claim_id,reviewer_identity=actor,**update.model_dump()); self.items[claim_id]=(brief,progress)
            return progress.model_copy(deep=True)

store=DemoStore()
