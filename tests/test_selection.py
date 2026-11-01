"""Synthetic indexes prove selection/isolation; no licensed corpus or neural download."""
import hashlib
import json
from pathlib import Path

import pytest
from rag.core import RagError, digest, make_index, registry_policy
from rag.selection import load_catalog, resolve_policy
from rag.service import SelectedRetriever, compare_evidence, open_selected
from rag.retrieval import Retriever

A=('allianz-au','travel','comprehensive','prepared-2025-12-19-pol849-imp3748')
C=('chubb-au','leisure-travel-single-trip','overseas-comprehensive','prepared-2025-10-30-cah-auctis-pds-1025')


class Fake:
    identity='synthetic-vector-double'
    def encode(self,texts):
        return [[1,.5] if 'baggage' in t.lower() else [.5,1] for t in texts]


def synthetic_selected(args):
    selection=resolve_policy(*args)
    pages=['Claims\nSynthetic baggage theft evidence only. Keep a receipt and report the loss. '*8]
    policy=selection.policy.model_copy(update={'canonical_text_sha256':digest(pages),'page_count':1})
    selection=selection.model_copy(update={'policy':policy})
    return SelectedRetriever(selection,Retriever(make_index(policy,pages,180,30),Fake()))


def test_catalog_shared_documents_and_stable_ids():
    catalog=load_catalog()
    for insurer in catalog.insurers:
        if insurer.availability=='verified':
            for product in insurer.products:
                assert len(product.editions)>=1
                assert len(product.editions[0].plan_ids)>1
    selection=resolve_policy(*C)
    assert selection.document_id=='sha256:'+selection.policy.sha256
    other=resolve_policy(C[0],C[1],'overseas-prestige',C[3])
    assert other.document_id==selection.document_id
    assert other.edition==selection.edition
    assert selection.lifecycle_status=='unknown'


@pytest.mark.parametrize('args',[
    (None,*A[1:]), (A[0],None,*A[2:]), (A[0],A[1],None,A[3]), (*A[:3],None),
    ('unknown',*A[1:]),(A[0],'unknown',*A[2:]),(A[0],A[1],'unsupported',A[3]),
    (*A[:3],'latest'),(*A[:3],C[3]),(C[0],A[1],C[2],C[3]),
])
def test_missing_unknown_mismatched_selection_rejected(args):
    with pytest.raises(RagError):resolve_policy(*args)


def test_unavailable_sources_not_selectable(tmp_path):
    from rag.selection import CATALOG
    catalog=json.loads(CATALOG.read_text())
    insurer=next(i for i in catalog['insurers'] if i['insurer_id']=='covermore-au')
    insurer.update(availability='unavailable',unavailable_reason='Synthetic access failure',products=[])
    path=tmp_path/'catalog.json';path.write_text(json.dumps(catalog))
    with pytest.raises(RagError,match='unavailable'):
        resolve_policy('covermore-au','travel','international-comprehensive','unknown',catalog_path=path)


@pytest.mark.parametrize('mode',['bm25','semantic','hybrid'])
def test_cross_insurer_results_never_share_chunk_ids(mode):
    allianz=synthetic_selected(A)
    chubb=synthetic_selected(C)
    query='baggage theft'
    a=allianz.search(query,mode=mode)
    c=chubb.search(query,mode=mode)
    assert a and c
    assert {r['chunk_id'] for r in a}.isdisjoint({r['chunk_id'] for r in c})
    assert all(r['insurer_id']=='chubb-au' and r['pds_id']=='chubb-au-single-trip' for r in c)
    assert all(r['product_id']==C[1] and r['plan_id']==C[2] and r['edition']==C[3] for r in c)
    assert all(r['document_id'].startswith('sha256:') and r['plan_applicability']=='not_established' for r in c)
    assert all('decision' not in r for r in [*a,*c])


def test_selected_index_mismatch_rejected_before_retrieval():
    allianz=synthetic_selected(A);chubb=synthetic_selected(C)
    with pytest.raises(RagError,match='does not match'):
        SelectedRetriever(chubb.selection,allianz.retriever)


def test_comparison_keeps_two_independent_contexts():
    selections=[synthetic_selected(A),synthetic_selected(C)]
    mapping={s.selection.insurer_id:s for s in selections}
    calls=[]
    def factory(selection,mode):
        calls.append(selection.insurer_id)
        return mapping[selection.insurer_id]
    groups=compare_evidence('baggage theft',[s.selection for s in selections],mode='bm25',factory=factory)
    assert calls==['allianz-au','chubb-au']
    assert len(groups)==2
    for group in groups:
        assert all(r['insurer_id']==group['selection']['insurer_id'] for r in group['evidence'])
    with pytest.raises(RagError,match='Duplicate'):
        compare_evidence('baggage',[selections[0].selection]*2,factory=factory)


@pytest.mark.parametrize('mutation',['duplicate_insurer','duplicate_product','duplicate_plan','duplicate_edition','wrong_document','wrong_plans'])
def test_duplicate_conflicting_catalog_rejected(tmp_path,mutation):
    from rag.selection import CATALOG
    catalog=json.loads(CATALOG.read_text());insurer=catalog['insurers'][0];product=insurer['products'][0]
    if mutation=='duplicate_insurer':catalog['insurers'].append(insurer)
    elif mutation=='duplicate_product':insurer['products'].append(product)
    elif mutation=='duplicate_plan':product['plans'].append(product['plans'][0])
    elif mutation=='duplicate_edition':product['editions'].append(product['editions'][0])
    elif mutation=='wrong_document':product['editions'][0]['document_id']='sha256:wrong'
    elif mutation=='wrong_plans':product['editions'][0]['plan_ids']=['imaginary']
    path=tmp_path/'catalog.json';path.write_text(json.dumps(catalog))
    with pytest.raises(RagError):load_catalog(path)


def test_multiple_products_are_supported_without_guessing(tmp_path):
    from rag.selection import CATALOG
    from rag.core import REGISTRY
    import copy
    catalog=json.loads(CATALOG.read_text());registry=json.loads(REGISTRY.read_text())
    second=copy.deepcopy(catalog['insurers'][0]['products'][0]);second['product_id']='synthetic-second-product'
    second['editions'][0]['pds_id']='synthetic-other-document'
    catalog['insurers'][0]['products'].append(second)
    policy=copy.deepcopy(registry['policies'][0]);policy['pds_id']='synthetic-other-document';registry['policies'].append(policy)
    cat=tmp_path/'catalog.json';reg=tmp_path/'registry.json';cat.write_text(json.dumps(catalog));reg.write_text(json.dumps(registry))
    first=resolve_policy(*A,catalog_path=cat,registry_path=reg)
    other=resolve_policy(A[0],'synthetic-second-product',A[2],A[3],catalog_path=cat,registry_path=reg)
    assert first.product_id!=other.product_id
    with pytest.raises(RagError):resolve_policy(A[0],None,A[2],A[3],catalog_path=cat,registry_path=reg)


def test_allianz_baseline_files_unchanged():
    root=Path(__file__).parents[1]
    files={
        'evaluations/pds_queries.json':'3a1884090346c56dc0fcdd0e775a4e3356274afb7f0be5808c68e17d855c1159',
        'evaluations/retrieval_results.json':'683b3910551fcdbf18fe9f1455a5cb538cd9455e8bb69a2e1b18c64f87ebe645',
        'evaluations/example_citation.json':'e53d471b24b3d75cc4dfb1cc124ffd90151c7aca3ba721a8690310e2b64ab51b',
    }
    for name,expected in files.items():assert hashlib.sha256((root/name).read_bytes()).hexdigest()==expected
    assert registry_policy('allianz-au-travel',A[3]).sha256=='cd38cfc46066384fcdfc5b7724933ac197d158f12ef4d4d8844e779eaf05cbf1'


@pytest.mark.parametrize('missing',['--insurer-id','--product-id','--plan-id','--edition'])
def test_selection_cli_fails_before_loading(missing,monkeypatch,capsys):
    import rag.__main__ as cli
    flags=['--insurer-id',A[0],'--product-id',A[1],'--plan-id',A[2],'--edition',A[3]]
    i=flags.index(missing);del flags[i:i+2]
    monkeypatch.setattr('sys.argv',['rag','policy-search','--query','baggage','--mode','bm25',*flags])
    monkeypatch.setattr(cli,'load_index',lambda *args:pytest.fail('Index loaded before selection validation'))
    with pytest.raises(SystemExit) as e:cli.main()
    assert e.value.code==2
    assert 'required' in capsys.readouterr().err


def test_selection_cli_candidate_forwarding(monkeypatch,capsys):
    import rag.__main__ as cli
    import rag.service as service
    selected=synthetic_selected(C);captured=[]
    class Spy:
        def search(self,*args):
            captured.append(args[-1]);return selected.search(*args)
    monkeypatch.setattr(service,'open_selected',lambda *args:Spy())
    monkeypatch.setattr('sys.argv',['rag','policy-search','--query','baggage','--mode','bm25','--candidate-k','12',
        '--insurer-id',C[0],'--product-id',C[1],'--plan-id',C[2],'--edition',C[3]])
    cli.main()
    assert captured==[12]
    assert all(r['insurer_id']==C[0] for r in json.loads(capsys.readouterr().out))


def test_missing_catalog_fails_without_fallback(tmp_path):
    with pytest.raises(RagError,match='catalogue'):
        resolve_policy(*A,catalog_path=tmp_path/'missing.json')


def test_missing_selected_index_fails_before_model_load(tmp_path):
    with pytest.raises(RagError,match='missing policy index'):
        open_selected(resolve_policy(*C),root=tmp_path)


def test_ambiguous_document_binding_rejected(tmp_path):
    from rag.selection import CATALOG
    import copy
    catalog=json.loads(CATALOG.read_text());other=copy.deepcopy(catalog['insurers'][0]['products'][0])
    other['product_id']='other-product';catalog['insurers'][0]['products'].append(other)
    path=tmp_path/'catalog.json';path.write_text(json.dumps(catalog))
    with pytest.raises(RagError,match='Ambiguous document'):
        load_catalog(path)


def test_mixed_selection_cli_identifiers_rejected(monkeypatch,capsys):
    import rag.__main__ as cli
    monkeypatch.setattr('sys.argv',['rag','policy-search','--query','baggage','--pds-id','allianz-au-travel'])
    with pytest.raises(SystemExit) as e:cli.main()
    assert e.value.code==2
    assert 'not --pds-id' in capsys.readouterr().err


N=('nib-travel-au','international-travel','comprehensive','prepared-2026-07-20-imp3833')
N_OLD=('nib-travel-au','international-travel','comprehensive','prepared-2024-08-05-np-int-07-05aug2024')
D=('nib-travel-au','domestic-travel','australian-travel','prepared-2024-02-07-np-dom-06-07feb2024')


def test_nib_brand_underwriter_products_and_editions():
    current=resolve_policy(*N);older=resolve_policy(*N_OLD);domestic=resolve_policy(*D)
    assert current.insurer_name=='nib Travel Insurance'
    assert current.insurer_legal_name=='Pacific International Insurance Pty Ltd'
    assert current.policy.insurer==current.insurer_legal_name
    assert current.product_id==older.product_id!=domestic.product_id
    assert current.document_id!=older.document_id!=domestic.document_id
    assert current.policy.effective_date=='2026-09-01'
    assert older.policy.effective_date=='2024-09-17'
    assert domestic.policy.effective_date=='2024-03-15'
    assert current.lifecycle_status==older.lifecycle_status=='unknown'


@pytest.mark.parametrize('args',[N,N_OLD,D])
@pytest.mark.parametrize('mode',['bm25','semantic','hybrid'])
def test_nib_results_remain_in_explicit_product_edition(args,mode):
    selected=synthetic_selected(args)
    results=selected.search('baggage theft',mode=mode)
    assert results
    assert all(r['insurer_id']==args[0] and r['product_id']==args[1] and r['edition']==args[3] for r in results)
    assert all(r['insurer_legal_name']=='Pacific International Insurance Pty Ltd' for r in results)
    assert all(r['plan_applicability']=='not_established' and 'decision' not in r for r in results)


def test_nib_edition_swap_is_rejected():
    current=synthetic_selected(N);older=synthetic_selected(N_OLD)
    with pytest.raises(RagError):SelectedRetriever(current.selection,older.retriever)
    assert {c.chunk_id for c in current.retriever.index.chunks}.isdisjoint(
        {c.chunk_id for c in older.retriever.index.chunks})


def test_nib_cannot_select_domestic_plan_in_international_product():
    with pytest.raises(RagError,match='Unsupported'):
        resolve_policy(N[0],N[1],D[2],N[3])
    with pytest.raises(RagError,match='edition'):
        resolve_policy(D[0],D[1],D[2],N[3])


def test_three_insurer_namespaces_are_disjoint():
    selected=[synthetic_selected(a) for a in [A,C,N]]
    ids=[{r['chunk_id'] for r in s.search('baggage theft',mode='hybrid')} for s in selected]
    assert all(ids[i].isdisjoint(ids[j]) for i in range(3) for j in range(i+1,3))



M=('covermore-au','travel','international-comprehensive','prepared-2025-09-18-issue7-cpc-cbi')


def test_covermore_uploaded_source_and_shared_seven_plans():
    selection=resolve_policy(*M)
    assert selection.insurer_legal_name=='Zurich Australian Insurance Limited'
    assert selection.policy.prepared_date=='2025-09-18'
    assert selection.policy.effective_date=='2025-10-15'
    assert selection.policy.page_count==56
    assert selection.policy.document_code=='PDS Issue 7 (CPC | CBI)'
    assert selection.source_acquisition=='user_upload'
    assert selection.remote_bytes_verified is False
    product=next(i for i in load_catalog().insurers if i.insurer_id==M[0]).products[0]
    assert len(product.plans)==7
    assert len(product.editions)==1
    assert resolve_policy(M[0],M[1],'domestic-basic',M[3]).document_id==selection.document_id


@pytest.mark.parametrize('mode',['bm25','semantic','hybrid'])
def test_covermore_has_separate_namespace_and_visible_upload_provenance(mode):
    selected=synthetic_selected(M)
    results=selected.search('baggage theft',mode=mode)
    assert results
    other_ids=set()
    for args in [A,C,N]:
        other_ids.update(r['chunk_id'] for r in synthetic_selected(args).search('baggage theft',mode=mode))
    assert not {r['chunk_id'] for r in results} & other_ids
    assert all(r['insurer_id']=='covermore-au' and r['source_acquisition']=='user_upload' for r in results)
    assert all(r['remote_bytes_verified'] is False and r['source_context_warning'] for r in results)
    assert all(r['plan_applicability']=='not_established' and 'decision' not in r for r in results)


def test_commercial_covermore_products_are_not_in_leisure_catalog():
    for product in ['business','corporate']:
        with pytest.raises(RagError,match='product'):
            resolve_policy(M[0],product,M[2],M[3])


def test_covermore_requires_explicit_local_file_instead_of_claiming_download():
    from rag.ingest import download
    with pytest.raises(RagError,match='user upload'):
        download(resolve_policy(*M).policy)


def test_claimed_download_without_remote_verification_is_rejected(tmp_path):
    from rag.selection import CATALOG
    catalog=json.loads(CATALOG.read_text())
    edition=next(i for i in catalog['insurers'] if i['insurer_id']==M[0])['products'][0]['editions'][0]
    edition['source_acquisition']='official_download'
    path=tmp_path/'catalog.json';path.write_text(json.dumps(catalog))
    with pytest.raises(RagError,match='provenance'):
        load_catalog(path)


def test_uploaded_source_cannot_drop_provenance_through_legacy_cli(monkeypatch,capsys):
    import rag.__main__ as cli
    monkeypatch.setattr('sys.argv',['rag','search','--query','baggage',
        '--pds-id','covermore-au-travel','--edition',M[3]])
    monkeypatch.setattr(cli,'load_index',lambda *args:pytest.fail('Legacy index loaded for uploaded source'))
    with pytest.raises(SystemExit) as error:cli.main()
    assert error.value.code==2
    assert 'policy-search' in capsys.readouterr().err


@pytest.mark.parametrize('insurer,product,expected',[
    ('chubb-au','leisure-travel-single-trip',{
        'overseas-essential','overseas-comprehensive','overseas-prestige','domestic'}),
    ('covermore-au','travel',{
        'international-basic','international-comprehensive','international-comprehensive-plus',
        'domestic-basic','domestic-comprehensive','domestic-comprehensive-plus','inbound'}),
])
def test_list_plans_cli_is_catalogue_only(insurer,product,expected,monkeypatch,capsys):
    import rag.__main__ as cli
    import rag.service as service
    import rag.semantic as semantic
    def prohibited(*args,**kwargs):
        pytest.fail('Plan listing must not load an index, model or selected policy')
    monkeypatch.setattr(cli,'load_index',prohibited)
    monkeypatch.setattr(cli,'ingest',prohibited)
    monkeypatch.setattr(service,'open_selected',prohibited)
    monkeypatch.setattr(semantic,'MiniLM',prohibited)
    monkeypatch.setattr('sys.argv',['rag','policy-list-plans','--insurer-id',insurer,'--product-id',product])
    cli.main()
    result=json.loads(capsys.readouterr().out)
    assert {p['plan_id'] for p in result['plans']}==expected
    assert all(p['name'] for p in result['plans'])
    assert result['scope']=='catalogue_only'
    assert result['plan_applicability']=='not_established'
    assert 'plan_id' not in result and 'edition' not in result and 'decision' not in result
    if insurer=='covermore-au':
        assert result['source_editions'][0]['source_acquisition']=='user_upload'
        assert result['source_editions'][0]['remote_bytes_verified'] is False


@pytest.mark.parametrize('insurer,product',[
    (None,'travel'),('chubb-au',None),('unknown','travel'),('chubb-au','unknown'),
])
def test_list_plans_missing_or_unknown_identifiers(insurer,product,monkeypatch,capsys):
    import rag.__main__ as cli
    arguments=['rag','policy-list-plans']
    if insurer:arguments+=['--insurer-id',insurer]
    if product:arguments+=['--product-id',product]
    monkeypatch.setattr('sys.argv',arguments)
    with pytest.raises(SystemExit) as error:cli.main()
    assert error.value.code==2
    assert capsys.readouterr().err


def test_list_plans_unavailable_product_is_not_guessed(tmp_path):
    from rag.selection import CATALOG,list_plans
    data=json.loads(CATALOG.read_text());insurer=data['insurers'][0]
    insurer.update(availability='unavailable',unavailable_reason='Synthetic unavailable source',products=[])
    path=tmp_path/'catalog.json';path.write_text(json.dumps(data))
    with pytest.raises(RagError,match='unavailable'):
        list_plans(insurer['insurer_id'],'travel',catalog_path=path)


def test_list_plans_does_not_pick_latest_nib_edition():
    from rag.selection import list_plans
    result=list_plans('nib-travel-au','international-travel')
    assert len(result['plans'])==3
    assert {e['edition'] for e in result['source_editions']}=={N[3],N_OLD[3]}
    assert 'edition' not in result


@pytest.mark.parametrize('flag,value',[('--edition',C[3]),('--plan-id',C[2]),('--query','baggage')])
def test_list_plans_rejects_policy_selection_and_query(flag,value,monkeypatch,capsys):
    import rag.__main__ as cli
    monkeypatch.setattr('sys.argv',['rag','policy-list-plans','--insurer-id',C[0],
                                   '--product-id',C[1],flag,value])
    with pytest.raises(SystemExit) as error:cli.main()
    assert error.value.code==2
    assert 'does not select a policy' in capsys.readouterr().err
