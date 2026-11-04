"""Safe HTTP mapping only for known hosted service failures."""
from fastapi import HTTPException
from .storage import StateUnavailable


def call(operation, *args):
    try:
        return operation(*args)
    except StateUnavailable:
        raise HTTPException(503, 'durable_state_unavailable') from None
    except PermissionError as exc:
        message = 'not_found' if str(exc) == 'not_found' else 'permission_denied'
        raise HTTPException(404 if message == 'not_found' else 403, message) from None
    except KeyError:
        raise HTTPException(404, 'not_found') from None
    except ValueError as exc:
        known = {'claim_id_already_registered', 'review_version_conflict', 'invalid_review_transition',
                 'unknown_question_reference', 'unknown_evidence_reference', 'duplicate_reference'}
        if str(exc) in known:
            raise HTTPException(409, str(exc)) from None
        raise HTTPException(503, 'durable_state_unavailable') from None
