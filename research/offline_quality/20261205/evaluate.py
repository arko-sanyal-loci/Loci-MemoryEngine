"""Offline authored-fixture metrics only; no models, services or live data access."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re


def label(value):
    if type(value) is not str or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', value):
        raise ValueError('bounded ASCII identifier required')
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('bounded exact integer required')
    return value


def text(value):
    if type(value) is not str or not 1 <= len(value.encode()) <= 8192:
        raise ValueError('bounded nonempty text required')
    return value


def ranked(scored):
    """Descending finite score, exact document-ID ascending tie break."""
    if type(scored) is not list or len(scored) > 256:
        raise ValueError('bounded scored list required')
    rows = []
    for item in scored:
        if type(item) is not dict or set(item) != {'id', 'score'}:
            raise ValueError('exact id/score pair required')
        identifier, score = label(item['id']), item['score']
        if type(score) not in (int, float) or not -1e12 <= score <= 1e12 or not math.isfinite(score):
            raise ValueError('finite bounded nonbool score required')
        rows.append((identifier, score))
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError('duplicate ranked document')
    return [r[0] for r in sorted(rows, key=lambda row: (-row[1], row[0]))]


def retrieval_metrics(qrels, runs, *, k):
    """Grade>0 is MRR/recall relevance; graded gains use 2**grade-1.

    Empty/all-zero qrels are no-positive-judgment cases, excluded from MRR and
    reported separately. Treating them as true unanswerable requires complete
    judgments (explicitly asserted only by this authored synthetic fixture).
    """
    integer(k, 1, 256)
    if type(qrels) is not dict or not 1 <= len(qrels) <= 256 or type(runs) is not dict or set(runs) != set(qrels):
        raise ValueError('nonempty exact query coverage required')
    rows = []
    for query, grades in sorted(qrels.items()):
        label(query)
        if type(grades) is not dict or len(grades) > 256:
            raise ValueError('bounded graded qrels required')
        for doc, grade in grades.items():
            label(doc)
            integer(grade, 0, 3)
        ids = ranked(runs[query]); selected = ids[:k]
        positive = {doc for doc, grade in grades.items() if grade > 0}
        first = next((i for i, doc in enumerate(selected, 1) if doc in positive), None)
        dcg = sum((2 ** grades.get(doc, 0) - 1) / math.log2(i + 1) for i, doc in enumerate(selected, 1))
        ideal = sum((2 ** grade - 1) / math.log2(i + 1)
                    for i, grade in enumerate(sorted(grades.values(), reverse=True)[:k], 1))
        rows.append({'query': query, 'ranked_at_k': selected,
                     'positive_judgments': len(positive), 'abstained': not ids,
                     'unjudged_retrieved_at_k': [doc for doc in selected if doc not in grades],
                     'reciprocal_rank_at_k': (1 / first if first else 0.0) if positive else None,
                     'recall_at_k': len(positive.intersection(selected)) / len(positive) if positive else None,
                     'ndcg_at_k': dcg / ideal if ideal else None})
    relevant = [r for r in rows if r['positive_judgments']]
    no_positive = [r for r in rows if not r['positive_judgments']]
    return {'k': k, 'query_count': len(rows), 'mrr_denominator_queries': len(relevant),
            'no_positive_judgment_queries': len(no_positive),
            'abstentions_all_queries': sum(r['abstained'] for r in rows),
            'abstentions_no_positive_queries': sum(r['abstained'] for r in no_positive),
            'mrr_at_k': sum(r['reciprocal_rank_at_k'] for r in relevant) / len(relevant) if relevant else None,
            'mean_recall_at_k': sum(r['recall_at_k'] for r in relevant) / len(relevant) if relevant else None,
            'mean_ndcg_at_k': sum(r['ndcg_at_k'] for r in relevant) / len(relevant) if relevant else None,
            'rows': rows}


def render(ids, documents):
    return '\n'.join('[' + identifier + '] ' + documents[identifier] for identifier in ids)


def token_count(context):
    """Synthetic tokenizer only: maximal non-whitespace spans, including IDs."""
    return len(context.split())


def pack_whole_documents(ids, documents, budget):
    integer(budget, 1, 4096)
    kept = []
    for identifier in ids:
        if token_count(render(kept + [identifier], documents)) <= budget:
            kept.append(identifier)
    return kept


def fixture_answer(context, field):
    # A fixture-only deterministic field extractor, not natural-language reasoning.
    matches = re.findall(r'(?<![a-zA-Z0-9_])' + re.escape(field) + r'=([a-zA-Z0-9_-]+);', context)
    return matches[0] if matches else None


def evaluate(fixture):
    if type(fixture) is not dict or set(fixture) != {'format', 'k', 'budget', 'documents', 'queries', 'runs'} or fixture['format'] != 'loci.offline-quality-fixture.v1':
        raise ValueError('exact fixture format required')
    integer(fixture['k'], 1, 256); integer(fixture['budget'], 1, 4096)
    documents = fixture['documents']
    if type(documents) is not dict or not 1 <= len(documents) <= 256:
        raise ValueError('nonempty bounded documents required')
    for identifier, body in documents.items():
        label(identifier); text(body)
    queries = fixture['queries']
    if type(queries) is not list or not 1 <= len(queries) <= 256:
        raise ValueError('nonempty bounded queries required')
    qrels, by_query = {}, {}
    for query in queries:
        if type(query) is not dict or set(query) != {'id', 'qrels', 'field', 'expected', 'required_evidence'}:
            raise ValueError('exact query schema required')
        identifier = label(query['id'])
        if identifier in by_query:
            raise ValueError('duplicate query ID')
        label(query['field'])
        if query['expected'] is not None:label(query['expected'])
        if type(query['required_evidence']) is not list or len(query['required_evidence']) > 16:
            raise ValueError('bounded exact evidence list required')
        seen = set()
        for evidence in query['required_evidence']:
            if type(evidence) is not dict or set(evidence) != {'document', 'text'}:
                raise ValueError('exact evidence descriptor required')
            doc, fragment = label(evidence['document']), text(evidence['text'])
            if doc not in documents or fragment not in documents[doc] or (doc, fragment) in seen:
                raise ValueError('evidence must be unique and exactly present in corpus')
            seen.add((doc, fragment))
        qrels[identifier] = query['qrels']; by_query[identifier] = query
    runs = fixture['runs']
    if type(runs) is not dict or set(runs) != {'baseline', 'candidate'}:
        raise ValueError('exact paired fixture runs required')
    result = {}
    for name, run in runs.items():
        metrics = retrieval_metrics(qrels, run, k=fixture['k'])
        for grades in qrels.values():
            if any(doc not in documents for doc in grades):raise ValueError('qrel document absent from corpus')
        compression = []
        for query_id, query in sorted(by_query.items()):
            ids = ranked(run[query_id])
            if any(doc not in documents for doc in ids):raise ValueError('ranked document absent from corpus')
            ids = ids[:fixture['k']]
            kept = pack_whole_documents(ids, documents, fixture['budget'])
            full, packed = render(ids, documents), render(kept, documents)
            requirements = query['required_evidence']
            retained = sum(e['document'] in kept and e['text'] in documents[e['document']] for e in requirements)
            # Gold is read only for scoring after packing; the packer never sees it.
            full_retained = sum(e['document'] in ids and e['text'] in documents[e['document']] for e in requirements)
            compression.append({'query': query_id, 'input_tokens': token_count(full),
                                'output_tokens': token_count(packed), 'kept_document_ids': kept,
                                'required_evidence_count': len(requirements), 'input_exact_evidence_retained': full_retained,
                                'output_exact_evidence_retained': retained,
                                'complete_required_evidence_after_packing': retained == len(requirements) if requirements else None,
                                'full_fixture_answer': fixture_answer(full, query['field']),
                                'packed_fixture_answer': fixture_answer(packed, query['field']),
                                'full_fixture_answer_exact_match': fixture_answer(full, query['field']) == query['expected'],
                                'packed_fixture_answer_exact_match': fixture_answer(packed, query['field']) == query['expected']})
        total_in = sum(r['input_tokens'] for r in compression); total_out = sum(r['output_tokens'] for r in compression)
        result[name] = {'retrieval': metrics, 'compression': {'tokenizer': 'synthetic_whitespace_v1',
                        'budget_per_query': fixture['budget'], 'input_tokens': total_in, 'output_tokens': total_out,
                        'token_savings_fraction': (total_in-total_out)/total_in if total_in else None,
                        'evidence_query_count': sum(bool(r['required_evidence_count']) for r in compression),
                        'full_fixture_answer_exact_matches': sum(r['full_fixture_answer_exact_match'] for r in compression),
                        'packed_fixture_answer_exact_matches': sum(r['packed_fixture_answer_exact_match'] for r in compression),
                        'answer_query_count': len(compression), 'rows': compression}}
    return {'format': 'loci.offline-quality-result.v1', 'runs': result, 'production_admission': False,
            'limits': ['Authored synthetic rankings, not measured live retrieval or model performance.',
                       'MRR treats any grade>0 as relevant; it does not prove all evidence or correct answers.',
                       'No-positive qrels excluded from MRR; abstentions counted separately, not scored as reciprocal rank1.',
                       'Unjudged documents treated as gain0; judgments complete only for this fixture by construction.',
                       'Whole-document packing drops documents; it is a lossy fixture compressor, not the production compressor.',
                       'Whitespace counts are not model-token or cloud-credit measurements.',
                       'Answer exact-match is deterministic fixture field extraction, not LLM answer accuracy.',
                       'No private records, inference, GPU, downloads or previous frozen studies used.']}


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    with args.fixture.open('rb') as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:raise ValueError('fixture exceeds256KiB')
    fixture = json.loads(raw, object_pairs_hook=strict_object,
                         parse_constant=lambda value: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    output = evaluate(fixture)
    output['fixture_sha256'] = hashlib.sha256(raw).hexdigest()
    output['evaluator_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    encoded = json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + '\n'
    if args.output:
        with args.output.open('x') as stream:stream.write(encoded)
    else:print(encoded, end='')


if __name__ == '__main__':main()
