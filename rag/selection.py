"""Typed hierarchy above the unchanged source-document registry (v1)."""
from pathlib import Path
from typing import Literal
import json
from pydantic import Field
from rag.core import Contract, Policy, REGISTRY, RagError, registry_policy

CATALOG = Path(__file__).with_name('catalog.json')


class Plan(Contract):
    plan_id: str = Field(pattern=r'^[a-z0-9-]+$')
    name: str


class Edition(Contract):
    edition: str
    pds_id: str
    document_id: str
    plan_ids: list[str] = Field(min_length=1)
    lifecycle_status: Literal['unknown', 'current', 'superseded', 'withdrawn']
    lifecycle_note: str
    plan_filtering: Literal['not_established']
    source_acquisition: Literal['official_download', 'user_upload'] = 'official_download'
    remote_bytes_verified: bool = True


class Product(Contract):
    product_id: str = Field(pattern=r'^[a-z0-9-]+$')
    name: str
    plans: list[Plan]
    editions: list[Edition]


class Insurer(Contract):
    insurer_id: str = Field(pattern=r'^[a-z0-9-]+$')
    name: str
    legal_name: str | None
    availability: Literal['verified', 'unavailable']
    unavailable_reason: str | None
    products: list[Product]


class Catalog(Contract):
    schema_version: Literal[2]
    insurers: list[Insurer]


class PolicySelection(Contract):
    insurer_id: str
    insurer_name: str
    insurer_legal_name: str
    product_id: str
    product_name: str
    plan_id: str
    plan_name: str
    edition: str
    document_id: str
    lifecycle_status: str
    plan_applicability: Literal['not_established'] = 'not_established'
    source_acquisition: Literal['official_download', 'user_upload'] = 'official_download'
    remote_bytes_verified: bool = True
    policy: Policy


def unique(values, label):
    if len(values) != len(set(values)):
        raise RagError(f'Duplicate or conflicting {label}')


def load_catalog(path: Path = CATALOG, registry_path: Path = REGISTRY) -> Catalog:
    try:
        catalog = Catalog.model_validate_json(path.read_text())
        unique([i.insurer_id for i in catalog.insurers], 'insurer identifiers')
        document_bindings = set()
        for insurer in catalog.insurers:
            unique([p.product_id for p in insurer.products], 'product identifiers')
            if insurer.availability == 'unavailable' and (insurer.products or not insurer.unavailable_reason):
                raise RagError('Unavailable insurer must have a reason and no selectable products')
            if insurer.availability == 'verified' and (not insurer.products or not insurer.legal_name):
                raise RagError('Verified insurer requires legal name and products')
            for product in insurer.products:
                unique([p.plan_id for p in product.plans], 'plan identifiers')
                unique([e.edition for e in product.editions], 'product editions')
                plans = {p.plan_id: p.name for p in product.plans}
                for edition in product.editions:
                    if edition.source_acquisition == 'official_download' and not edition.remote_bytes_verified:
                        raise RagError('Downloaded provenance requires verified remote bytes')
                    unique(edition.plan_ids, 'edition plans')
                    if not set(edition.plan_ids) <= plans.keys():
                        raise RagError('Edition references unsupported plan')
                    policy = registry_policy(edition.pds_id, edition.edition, registry_path)
                    if edition.document_id != 'sha256:' + policy.sha256 or policy.insurer != insurer.legal_name:
                        raise RagError('Document hash/insurer binding mismatch')
                    if {plans[id] for id in edition.plan_ids} != set(policy.plans):
                        raise RagError('Plan names do not match verified source metadata')
                    identity = (edition.pds_id, edition.edition)
                    if identity in document_bindings:
                        raise RagError('Ambiguous document bound to multiple products')
                    document_bindings.add(identity)
        return catalog
    except (OSError, ValueError) as exc:
        if isinstance(exc, RagError):
            raise
        raise RagError('Invalid or missing policy catalogue') from exc


def resolve_product(insurer_id: str | None, product_id: str | None,
                    catalog_path: Path = CATALOG, registry_path: Path = REGISTRY) -> tuple[Insurer, Product]:
    if any(not isinstance(v, str) or not v.strip() for v in [insurer_id, product_id]):
        raise RagError('Explicit insurer and product are required')
    catalog = load_catalog(catalog_path, registry_path)
    insurers = [i for i in catalog.insurers if i.insurer_id == insurer_id]
    if len(insurers) != 1:
        raise RagError('Unknown or ambiguous insurer')
    insurer = insurers[0]
    if insurer.availability != 'verified':
        raise RagError(f'Insurer source unavailable: {insurer.unavailable_reason}')
    products = [p for p in insurer.products if p.product_id == product_id]
    if len(products) != 1:
        raise RagError('Unknown or ambiguous product')
    return insurer, products[0]


def list_plans(insurer_id: str | None, product_id: str | None,
               catalog_path: Path = CATALOG, registry_path: Path = REGISTRY) -> dict:
    insurer, product = resolve_product(insurer_id, product_id, catalog_path, registry_path)
    registered = {plan_id for binding in product.editions for plan_id in binding.plan_ids}
    if not registered:
        raise RagError('No registered plan evidence for this product')
    return {
        'insurer_id': insurer.insurer_id, 'insurer_name': insurer.name,
        'insurer_legal_name': insurer.legal_name,
        'product_id': product.product_id, 'product_name': product.name,
        'scope': 'catalogue_only', 'plan_applicability': 'not_established',
        'plans': [p.model_dump() for p in sorted(product.plans, key=lambda p: p.plan_id)
                  if p.plan_id in registered],
        'source_editions': [
            {'edition': e.edition, 'source_acquisition': e.source_acquisition,
             'remote_bytes_verified': e.remote_bytes_verified}
            for e in sorted(product.editions, key=lambda e: e.edition)
        ],
    }


def resolve_policy(insurer_id: str | None, product_id: str | None,
                   plan_id: str | None, edition: str | None,
                   catalog_path: Path = CATALOG, registry_path: Path = REGISTRY) -> PolicySelection:
    if any(not isinstance(v, str) or not v.strip() for v in [insurer_id, product_id, plan_id, edition]):
        raise RagError('Explicit insurer, product, plan and edition are required')
    insurer, product = resolve_product(insurer_id, product_id, catalog_path, registry_path)
    editions = [e for e in product.editions if e.edition == edition]
    if len(editions) != 1:
        raise RagError('Unknown or ambiguous edition')
    binding = editions[0]
    plans = [p for p in product.plans if p.plan_id == plan_id and plan_id in binding.plan_ids]
    if len(plans) != 1:
        raise RagError('Unsupported or ambiguous plan')
    policy = registry_policy(binding.pds_id, binding.edition, registry_path)
    return PolicySelection(insurer_id=insurer.insurer_id, insurer_name=insurer.name, insurer_legal_name=insurer.legal_name,
                           product_id=product.product_id, product_name=product.name,
                           plan_id=plans[0].plan_id, plan_name=plans[0].name,
                           edition=binding.edition, document_id=binding.document_id,
                           lifecycle_status=binding.lifecycle_status, policy=policy,
                           source_acquisition=binding.source_acquisition, remote_bytes_verified=binding.remote_bytes_verified)
