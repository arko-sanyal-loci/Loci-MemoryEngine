"""Lossless, bounded public-evaluation chunk planning; no model/index/store IO.

Only accepts the label-free adapter view. Byte bounds are not token admission.
All histories are retained or the whole plan is refused; no relevance selection.
"""
import hashlib
import json
import re

HEX = re.compile(r'[0-9a-f]{64}')
FIELDS = {'format', 'bank_id', 'query', 'query_date', 'sources', 'time_policy',
          'source_file_provenance_verified', 'private_user_authorization'}


def _text(value, limit):
    if type(value) is not str or not value or len(value.encode('utf-8')) > limit:
        raise ValueError('bounded nonempty UTF-8 string required')
    return value


def _id(value):
    if type(value) is not str or HEX.fullmatch(value) is None:
        raise ValueError('opaque adapter ID required')
    return value


def _pieces(content, limit):
    start = used = 0
    for end, character in enumerate(content):
        size = len(character.encode('utf-8'))
        if used + size > limit:
            yield start, end, content[start:end]
            start, used = end, 0
        used += size
    yield start, len(content), content[start:]


def plan_history(view, *, content_bytes=1024, max_chunks=32768):
    """Plan every complete turn, preserving source dates/roles and exact offsets.

    Limits apply to content UTF-8 bytes, excluding metadata/prefix framing. A real
    tokenizer and pinned model context check are mandatory before embedding.
    Returned metadata neither verifies file provenance nor authorizes private use.
    """
    if type(content_bytes) is not int or not 128 <= content_bytes <= 8192:
        raise ValueError('content byte budget must be an integer in [128,8192]')
    if type(max_chunks) is not int or not 1 <= max_chunks <= 65536:
        raise ValueError('bounded integer chunk capacity required')
    if type(view) is not dict or set(view) != FIELDS:
        raise ValueError('exact label-free adapter view required')
    if (view['format'] not in ('loci.public-evaluation-input.v1', 'loci.public-evaluation-input.v2')
            or view['time_policy'] != 'retain_source_strings_no_inferred_timezone'
            or view['source_file_provenance_verified'] is not False
            or view['private_user_authorization'] is not False):
        raise ValueError('unsupported preparation view; not an admission credential')
    occurrence_mode = view['format'] == 'loci.public-evaluation-input.v2'
    empty_turns = 0
    bank = _id(view['bank_id'])
    _text(view['query'], 8192)
    _text(view['query_date'], 128)
    sources = view['sources']
    if type(sources) is not list or not 1 <= len(sources) <= 512:
        raise ValueError('bounded complete source bank required')
    chunks, source_ids, turn_ids = [], set(), set()
    total_bytes = total_turns = 0
    for source in sources:
        if type(source) is not dict or set(source) != {'id', 'source_date', 'turns'}:
            raise ValueError('unsupported source metadata')
        sid = _id(source['id'])
        if sid in source_ids:
            raise ValueError('duplicate source ID')
        source_ids.add(sid)
        date = _text(source['source_date'], 128)
        turns = source['turns']
        if type(turns) is not list or not 1 <= len(turns) <= 4096:
            raise ValueError('bounded nonempty session required')
        for turn in turns:
            if type(turn) is not dict or set(turn) != {'id', 'role', 'content'}:
                raise ValueError('unsupported turn metadata')
            tid = _id(turn['id'])
            if tid in turn_ids:
                raise ValueError('duplicate turn ID')
            turn_ids.add(tid)
            if type(turn['role']) is not str or turn['role'] not in ('user', 'assistant'):
                raise ValueError('explicit conversational role required')
            if occurrence_mode:
                content = turn['content']
                if type(content) is not str or len(content.encode('utf-8')) > 262144:
                    raise ValueError('bounded occurrence content required')
            else:
                content = _text(turn['content'], 65536)
            empty_turns += int(not content)
            total_bytes += len(content.encode('utf-8'))
            total_turns += 1
            if total_bytes > 8 * 1024 * 1024 or total_turns > 32768:
                raise ValueError('complete bank exceeds preparation capacity')
            for start, end, part in _pieces(content, content_bytes):
                if len(chunks) >= max_chunks:
                    raise ValueError('complete bank exceeds chunk capacity; no truncation')
                digest = hashlib.sha256(part.encode('utf-8')).hexdigest()
                identity = json.dumps([bank, sid, tid, start, end, digest], separators=(',', ':'))
                chunks.append({'id': hashlib.sha256(identity.encode()).hexdigest(),
                    'source_id': sid, 'turn_id': tid, 'source_date': date,
                    'role': turn['role'], 'start_codepoint': start, 'end_codepoint': end,
                    'content': part, 'content_sha256': digest, 'empty_content': not bool(part)})
    return {'format': 'loci.public-history-plan.v1', 'bank_id': bank,
        'query': view['query'], 'query_date': view['query_date'], 'chunks': chunks,
        'source_count': len(source_ids), 'turn_count': total_turns,
        'empty_turn_count': empty_turns, 'empty_turn_embedding_policy_required': bool(empty_turns),
        'content_utf8_bytes': total_bytes, 'content_byte_limit': content_bytes,
        'complete_history': True, 'token_admission_verified': False,
        'source_file_provenance_verified': False, 'private_user_authorization': False}


def source_ranking(plan, ranked_chunk_ids):
    """Evaluator-only projection to unique-source ranks; never consumes golds.

    Use this before source-level MRR so several chunks from the same source do
    not masquerade as independent retrieved sessions. Chunk-level metrics remain
    separate. Unknown or repeated chunk IDs are errors, not silently discarded.
    The plan must be the trusted return of plan_history(), not a client payload.
    """
    if type(ranked_chunk_ids) is not list or len(ranked_chunk_ids) > 65536:
        raise ValueError('bounded ranked chunk list required')
    mapping = {chunk['id']: chunk['source_id'] for chunk in plan['chunks']}
    seen_chunks, seen_sources, result = set(), set(), []
    for identifier in ranked_chunk_ids:
        _id(identifier)
        if identifier in seen_chunks or identifier not in mapping:
            raise ValueError('duplicate or foreign retrieved chunk')
        seen_chunks.add(identifier)
        source = mapping[identifier]
        if source not in seen_sources:
            seen_sources.add(source)
            result.append(source)
    return result
