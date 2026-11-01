"""Synthetic-only, offline retrieval tests. Real PDS evaluation is a separate command."""
import hashlib
import io
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from rag.core import (RagError, Chunk, Policy, chunk_pages, digest, load_index, make_index,
                      registry_policy, save_index, verify_quote)
from rag.ingest import download, extract_pages, ingest, verify_pdf_bytes, NoRedirect
from rag.retrieval import BM25, Retriever, Semantic, cosine, rrf
from rag.semantic import cached_vectors
from rag.evaluation import metrics

PDS='allianz-au-travel'
EDITION='prepared-2025-12-19-pol849-imp3748'
PAGES=[
    '4.1 Luggage and personal effects\nTheft of luggage and belongings during travel is described here. '
    'Keep receipts and a police report.\n4.1.2 What we do not cover\nUnattended bags are excluded. '*3,
    'Our Definitions\nExcess means a deduction from a claim. Medical treatment abroad requires evidence. '
    'The synthetic excess is $100. Retain invoices and medical reports. '*3,
]


def policy(pages=PAGES, **patch):
    return registry_policy(PDS, EDITION).model_copy(update={
        'pds_id':'synthetic', 'edition':'test', 'page_count':len(pages),
        'canonical_text_sha256':digest(pages), **patch})


@pytest.fixture
def index():
    return make_index(policy(), PAGES, size=180, overlap=30)


class FakeEmbedder:
    identity='test-neural-double-v1'
    calls=0
    def encode(self, texts):
        self.calls += 1
        return [[1.0, .1] if any(t in text.lower() for t in ['luggage','belongings','suitcase'])
                else [.1, 1.0] for text in texts]


def pdf(lines=None, encrypted=False):
    writer=PdfWriter()
    page=writer.add_blank_page(width=612,height=792)
    if lines:
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({
            NameObject('/F1'):DictionaryObject({NameObject('/Type'):NameObject('/Font'),
            NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})})})
        stream=DecodedStreamObject();stream.set_data(('BT /F1 12 Tf 50 700 Td ('+lines+') Tj ET').encode())
        page[NameObject('/Contents')]=writer._add_object(stream)
    if encrypted: writer.encrypt('synthetic')
    out=io.BytesIO();writer.write(out);return out.getvalue()


def test_valid_pds_ingestion_hash_and_reproducibility(tmp_path):
    content=pdf('Synthetic policy only')
    pages=extract_pages(content)
    p=policy(pages,sha256=hashlib.sha256(content).hexdigest())
    path=tmp_path/'index.json'
    first=ingest(p,path,content)
    original=path.read_bytes()
    second=ingest(p,path,content)
    assert first==second
    assert original==path.read_bytes()
    assert load_index(path,p)==first


def test_document_hash_verification():
    with pytest.raises(RagError,match='SHA-256'):
        verify_pdf_bytes(b'%PDF-test','0'*64)


@pytest.mark.parametrize('content', [b'not-pdf', b'%PDF-'+b'x'*(20*1024*1024)])
def test_pdf_byte_and_header_limits(content):
    with pytest.raises(RagError):verify_pdf_bytes(content,hashlib.sha256(content).hexdigest())


@pytest.mark.parametrize('content', [b'%PDF-invalid',pdf(),pdf('Synthetic',encrypted=True)])
def test_malformed_scanned_and_encrypted_pdf(content):
    with pytest.raises(RagError):extract_pages(content)


def test_pdf_deadline():
    with pytest.raises(RagError,match='deadline'):extract_pages(pdf('Synthetic'),timeout=0)


def test_no_partial_ingestion(tmp_path):
    pages=['Valid synthetic page','']
    with pytest.raises(RagError,match='partial'):
        make_index(policy(pages),pages)
    assert not (tmp_path/'index.json').exists()


def test_stable_ids_page_offsets_and_section_boundaries(index):
    assert index.chunks==chunk_pages(index.policy,index.pages,180,30)
    assert len({c.chunk_id for c in index.chunks})==len(index.chunks)
    for c in index.chunks:
        verify_quote(index,c)
        assert len(c.text)<=180
        if c.section:
            assert c.section.strip()
    assert any(c.section=='4.1.2 What we do not cover' for c in index.chunks)
    assert any(c.section=='Our Definitions' for c in index.chunks)


@pytest.mark.parametrize('field,value', [('text','fabricated'),('page',99),('start',9999),('chunk_id','bad'),('section','false')])
def test_corrupt_citation_rejected(index,field,value):
    with pytest.raises(RagError):verify_quote(index,index.chunks[0].model_copy(update={field:value}))


def test_no_chunk_crosses_heading():
    pages=['Excesses\n'+'x '*100+'\nOur Definitions\n'+'y '*100]
    p=policy(pages);chunks=chunk_pages(p,pages,150,30);boundary=pages[0].index('Our Definitions')
    assert not any(c.start<boundary<c.end for c in chunks)


@pytest.mark.parametrize('size,overlap',[(99,0),(900,900),(900,-1),(3001,10)])
def test_chunk_config_invalid(size,overlap):
    with pytest.raises(RagError):chunk_pages(policy(),PAGES,size,overlap)


def test_bm25_exact_terminology_limits_and_empty_corpus(index):
    results=BM25(index).search('synthetic excess $100',5)
    assert results
    c=next(c for c in index.chunks if c.chunk_id==results[0][0])
    assert 'excess' in c.text.lower()
    assert BM25(index).search('zzzznonexistent',5)==[]


def test_semantic_test_double_matches_paraphrase(index):
    result=Semantic(index,FakeEmbedder()).search('my suitcase vanished',1)
    c=next(c for c in index.chunks if c.chunk_id==result[0][0])
    assert 'luggage' in c.text.lower() or 'belongings' in c.text.lower()
    assert cosine([1,0],[1,0])==1


def test_rrf_uses_ranks_not_raw_score():
    ranks=rrf([[('a',900),('b',800)],[('b',.2),('c',.1)]])
    assert ranks[0][0]=='b'
    assert ranks[0][1]==pytest.approx(1/62+1/61)
    assert len(ranks)==3
    with pytest.raises(RagError):rrf([[('a',1),('a',2)]])


def test_hybrid_returns_verified_metadata_and_no_decision(index):
    response=Retriever(index,FakeEmbedder()).search('luggage theft','synthetic','test',mode='hybrid')
    assert response
    for result in response:
        assert result['edition']=='test'
        assert result['source_url']==index.policy.source_url
        assert result['fused_rank']==result['rank']
        assert result['bm25_rank'] is not None or result['semantic_rank'] is not None
        assert 'decision' not in result
        assert result['text']==index.pages[result['page']-1][result['start']:result['end']]


@pytest.mark.parametrize('query',[None,'','   ','!!!','x'*1001])
def test_empty_and_malformed_queries(index,query):
    with pytest.raises(RagError):Retriever(index).search(query,'synthetic','test',mode='bm25')


def test_unknown_edition_and_semantic_unavailability(index):
    with pytest.raises(RagError,match='edition'):Retriever(index).search('test','synthetic','unknown',mode='bm25')
    with pytest.raises(RagError,match='unavailable'):Retriever(index).search('test','synthetic','test')
    with pytest.raises(RagError,match='Unknown PDS'):registry_policy(PDS,'unknown')


def test_duplicate_registry_documents(tmp_path):
    path=tmp_path/'registry.json';p=registry_policy(PDS,EDITION).model_dump()
    path.write_text(json.dumps({'schema_version':1,'policies':[p,p]}))
    with pytest.raises(RagError,match='Duplicate'):registry_policy(PDS,EDITION,path)


def test_corrupt_missing_and_mismatched_indexes(index,tmp_path):
    path=tmp_path/'index.json'
    with pytest.raises(RagError):load_index(path,index.policy)
    save_index(path,index)
    data=json.loads(path.read_text());data['index']['pages'][0]+='forged'
    path.write_text(json.dumps(data))
    with pytest.raises(RagError):load_index(path,index.policy)
    data['sha256']=digest(data['index']);path.write_text(json.dumps(data))
    with pytest.raises(RagError):load_index(path,index.policy)
    path.unlink();save_index(path,index)
    with pytest.raises(RagError):load_index(path,index.policy.model_copy(update={'edition':'another'}))


def test_cache_reuse_and_corruption(index,tmp_path):
    fake=FakeEmbedder();path=tmp_path/'embeddings.json'
    first=cached_vectors(index,fake,path)
    assert cached_vectors(index,fake,path)==first
    assert fake.calls==1
    data=json.loads(path.read_text());data['vectors'][0]=[0,0];path.write_text(json.dumps(data))
    with pytest.raises(RagError):cached_vectors(index,fake,path)


def test_metrics_are_recall_not_hit_rate():
    recall,mrr=metrics(['wrong','a','b'],{'a','b','c'},5)
    assert recall==pytest.approx(2/3)
    assert mrr==.5
    assert metrics(['wrong'],{'a'})==(0,0)


def test_downloader_rejects_arbitrary_source():
    with pytest.raises(RagError,match='explicitly configured'):
        download(policy().model_copy(update={'source_url':'http://169.254.169.254/metadata'}))
    with pytest.raises(RagError,match='Redirect'):
        NoRedirect().redirect_request(None,None,302,'',{},'http://127.0.0.1')



def test_numbered_body_reference_is_not_heading():
    from rag.core import heading
    assert heading('6.1 Personal Liability, all other benefit limits and sub-limits') is None
    assert heading('2.1 Cancellation for cancelled services/facilities or alternative') is None
    assert heading('4.1.2 What we do not cover') == '4.1.2 What we do not cover'


def test_embedding_dimensions_and_nan_fail(index):
    with pytest.raises(RagError): Semantic(index,FakeEmbedder(),[[float('nan')]]*len(index.chunks))
    with pytest.raises(RagError): Semantic(index,FakeEmbedder(),[[0,0]]*len(index.chunks))
    with pytest.raises(RagError): cosine([1,0],[1])


@pytest.mark.parametrize('top_k',[0,101,True,1.5])
def test_invalid_top_k(index,top_k):
    with pytest.raises(RagError):Retriever(index).search('luggage','synthetic','test',top_k=top_k,mode='bm25')


def test_no_network_even_when_downloader_is_called():
    with pytest.raises(AssertionError,match='Network'):
        download(registry_policy(PDS,EDITION))


@pytest.mark.parametrize('arguments,expected', [
    ([],30), (['--candidate-k','12'],12),
    (['--candidate-k','5'],5), (['--candidate-k','100'],100),
], ids=['default','custom','equal_to_top_k','maximum'])
def test_cli_candidate_k_reaches_retriever(index,monkeypatch,capsys,arguments,expected):
    import rag.__main__ as cli
    captured=[]
    class RecordingRetriever(Retriever):
        def search(self,*args,**kwargs):
            captured.append(kwargs['candidate_k'])
            return super().search(*args,**kwargs)
    monkeypatch.setattr(cli,'registry_policy',lambda *args:index.policy)
    monkeypatch.setattr(cli,'load_index',lambda *args:index)
    monkeypatch.setattr(cli,'Retriever',RecordingRetriever)
    monkeypatch.setattr('sys.argv',['rag','search','--query','luggage theft','--mode','bm25',*arguments])
    cli.main()
    results=json.loads(capsys.readouterr().out)
    assert captured==[expected]
    assert results
    assert all(r['edition']=='test' and r['pds_id']=='synthetic' for r in results)
    assert all('decision' not in r for r in results)


@pytest.mark.parametrize('value',['4','0','101','not-an-integer'],
                         ids=['below_top_k','zero','above_maximum','non_integer'])
def test_cli_rejects_invalid_candidate_k_before_loading(value,monkeypatch,capsys):
    import rag.__main__ as cli
    def unexpected_load(*args):
        pytest.fail('Invalid arguments must fail before loading an index or model')
    monkeypatch.setattr(cli,'load_index',unexpected_load)
    monkeypatch.setattr('sys.argv',['rag','search','--query','luggage','--candidate-k',value])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code==2
    assert '--candidate-k' in capsys.readouterr().err


def test_explicit_local_file_cli_ingestion_is_hash_verified_and_repeatable(tmp_path,monkeypatch,capsys):
    import rag.__main__ as cli
    content=pdf('Synthetic local policy only')
    pages=extract_pages(content)
    p=policy(pages,sha256=hashlib.sha256(content).hexdigest())
    source=tmp_path/'synthetic policy.pdf';source.write_bytes(content)
    monkeypatch.setattr(cli,'registry_policy',lambda *args:p)
    monkeypatch.setattr(cli,'CACHE',tmp_path/'cache')
    monkeypatch.setattr('sys.argv',['rag','ingest','--source-file',str(source)])
    cli.main()
    assert json.loads(capsys.readouterr().out)['pages']==1
    path=tmp_path/'cache'/p.pds_id/p.edition/'verified-headings-v1-900-150'/'index.json'
    previous=path.read_bytes()
    cli.main();capsys.readouterr()
    assert path.read_bytes()==previous
    source.write_bytes(pdf('Different synthetic policy'))
    with pytest.raises(RagError,match='SHA-256'):
        cli.main()
    assert path.read_bytes()==previous


def test_source_file_rejected_for_search(monkeypatch,capsys):
    import rag.__main__ as cli
    monkeypatch.setattr('sys.argv',['rag','search','--query','luggage','--source-file','anything.pdf'])
    with pytest.raises(SystemExit) as error:cli.main()
    assert error.value.code==2
    assert 'only valid for ingestion' in capsys.readouterr().err


def test_covermore_profile_rejects_numbered_body_references():
    from rag.core import covermore_heading
    assert covermore_heading('SECTION 4: Amendment or Cancellation Costs;') is None
    assert covermore_heading('SECTION 21: Cruise Cover on pages 44-45 for details of') is None
    assert covermore_heading('SECTION 2: Additional Expenses or the plan You have.') is None
    assert covermore_heading('SECTION 5: Luggage and Travel')=='SECTION 5: Luggage and Travel'
