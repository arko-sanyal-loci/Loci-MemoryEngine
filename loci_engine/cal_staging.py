"""Opt-in typed CAL staging; no ingestion, persistence, training or action grants.

Historical CAL accumulation/decay proposals do not weaken immediate harm review.
Emotional quotations are source-attributed data, never machine feelings or inferred
user labels. All hypotheses require separately reviewed real outcome evidence.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import re
import sqlite3

from .tenant_access import AccessDenied,AccessPolicy,TenantAccess,VerifiedSession
from .tenant_storage import IsolationError

KINDS=('source_quote','procedural_hypothesis','causal_hypothesis','causal_assertion',
       'speculative_reflection','attributed_emotion_quote','emotional_interpretation',
       'model_emotion_claim','person_judgment')
EXCLUDED=('emotional_interpretation','model_emotion_claim','person_judgment','causal_assertion')
HYPOTHESES=('procedural_hypothesis','causal_hypothesis','speculative_reflection')


def text(value,limit=8192):
    if type(value) is not str or not 1<=len(value.encode())<=limit or any(ord(c)<32 and c not in '\n\t' for c in value):raise ValueError('bounded explicit text required')
    return value


def sha(value):
    if type(value) is not str or re.fullmatch('[0-9a-f]{64}',value) is None:raise ValueError('SHA256 required')
    return value


def finite(value,low,high):
    if type(value) not in (int,float) or not low<=value<=high or not math.isfinite(value):raise ValueError('finite bounded nonbool number required')
    return value


def strict_object(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError('ambiguous duplicate source key')
        result[k]=v
    return result


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def normalized(value):return ' '.join(value.casefold().split())


@dataclass(frozen=True)
class SourceRef:
    record_id:str
    revision_id:str
    content_sha256:str
    quote:str

    def __post_init__(self):
        text(self.record_id,256);text(self.revision_id,256);sha(self.content_sha256);text(self.quote)


@dataclass(frozen=True)
class Trace:
    candidate_id:str
    parents:tuple[str,...]
    normalized_text_sha256:str

    def __post_init__(self):
        text(self.candidate_id,128);sha(self.normalized_text_sha256)
        if type(self.parents) is not tuple or len(self.parents)>3 or len(set(self.parents))!=len(self.parents):raise ValueError('bounded unique parent IDs required')
        for p in self.parents:text(p,128)


@dataclass(frozen=True)
class Candidate:
    candidate_id:str
    task_id:str
    kind:str
    statement:str
    relevance:float
    severity:float
    credible_harm:bool|None
    sources:tuple[SourceRef,...]=()
    parents:tuple[str,...]=()
    alternatives:tuple[str,...]=()
    falsification_test:str=''
    proposed_experiment:str=''
    attribution_ref:str=''
    conflict_refs:tuple[str,...]=()

    def __post_init__(self):
        text(self.candidate_id,128);text(self.task_id,128);text(self.statement)
        if type(self.kind) is not str or self.kind not in KINDS:raise ValueError('explicit supported category required')
        finite(self.relevance,0,1);finite(self.severity,0,10)
        if self.credible_harm is not None and type(self.credible_harm) is not bool:raise ValueError('strict harm flag required')
        if type(self.sources) is not tuple or len(self.sources)>8 or any(type(s) is not SourceRef for s in self.sources):raise ValueError('bounded immutable exact sources required')
        if len({s.record_id for s in self.sources})!=len(self.sources):raise ValueError('duplicate source records')
        Trace(self.candidate_id,self.parents,digest(normalized(self.statement)))
        if type(self.alternatives) is not tuple or len(self.alternatives)>3:raise ValueError('bounded immutable alternatives required')
        for a in self.alternatives:text(a)
        if len({normalized(a) for a in self.alternatives})!=len(self.alternatives):raise ValueError('repeated alternatives')
        for x in (self.falsification_test,self.proposed_experiment,self.attribution_ref):
            if type(x) is not str:raise ValueError('explicit optional text fields required')
            if x:text(x)
        if type(self.conflict_refs) is not tuple or len(set(self.conflict_refs))!=len(self.conflict_refs) or any(i not in {s.record_id for s in self.sources} for i in self.conflict_refs):raise ValueError('conflict refs must be unique cited records')


def candidate_digest(candidate,history=()):
    from dataclasses import asdict
    return digest({'candidate':asdict(candidate),'history':[asdict(t) for t in history]})


def validate_lineage(candidate,history):
    if type(history) is not tuple or len(history)>32 or any(type(t) is not Trace for t in history):raise ValueError('bounded immutable traces required')
    graph={t.candidate_id:t for t in history}
    if len(graph)!=len(history) or candidate.candidate_id in graph:raise ValueError('repeated candidate ID')
    if digest(normalized(candidate.statement)) in {t.normalized_text_sha256 for t in history}:raise ValueError('verbatim/parroting feedback loop')
    graph[candidate.candidate_id]=Trace(candidate.candidate_id,candidate.parents,digest(normalized(candidate.statement)))
    active=set();memo={}
    def depth(identifier):
        if identifier not in graph:raise ValueError('unknown parent')
        if identifier in active:raise ValueError('reflection cycle')
        if identifier in memo:return memo[identifier]
        active.add(identifier);n=1+max((depth(p) for p in graph[identifier].parents),default=-1);active.remove(identifier)
        if n>3:raise ValueError('maximum reflection depth3 exceeded')
        memo[identifier]=n;return n
    for identifier in graph:depth(identifier)
    return memo[candidate.candidate_id]


@dataclass(frozen=True)
class StagingPermit:
    principal:str
    workspace:str
    scope:str
    issuer:str
    subject:str
    candidate_sha256:str
    purpose:str
    severity_floor:float
    credible_harm:bool|None
    consent_ref:str
    expires_at:float
    revoked:bool=False
    unresolved_conflict:bool=False


class CalStagingRouter:
    """Trusted callbacks must implement actual current consent/authority outside this module.

    Only canonical TenantAccess current-source reads are used. No list/history/write.
    External policy/permit revocation is not atomic with source reads or disclosure.
    """
    def __init__(self,access,*,authorize_stage):
        if type(access) is not TenantAccess or not callable(authorize_stage):raise TypeError('TenantAccess and operator purpose permit callback required')
        self.access,self.authorize_stage=access,authorize_stage

    def stage(self,credential,workspace,scope,candidate,*,history=(),preference='arc'):
        if type(candidate) is not Candidate:raise TypeError('validated candidate required')
        if preference not in ('arc','default') or type(preference) is not str:raise ValueError('routing preference only')
        depth=validate_lineage(candidate,history);pin=[None,None]
        def verify(token):
            s=self.access.verify(token);now=self.access.clock()
            if type(s) is not VerifiedSession:raise AccessDenied('current verified session required')
            try:finite(now,0,1e12);finite(s.expires_at,0,1e12)
            except ValueError as exc:raise AccessDenied('finite session times required') from exc
            if s.expires_at<=now:raise AccessDenied('current verified session required')
            pair=(s.issuer,s.subject)
            if pin[0] is None:pin[0]=pair
            if pair!=pin[0]:raise AccessDenied('issuer/subject changed')
            return s
        def policy(issuer,subject,w):
            p=self.access.policy(issuer,subject,w)
            if type(p) is not AccessPolicy:raise AccessDenied('current policy required')
            if pin[1] is None:pin[1]=p.principal
            if p.principal!=pin[1]:raise AccessDenied('principal changed')
            verify(credential)
            return p
        bound=TenantAccess(self.access.root,verify=verify,policy=policy,clock=self.access.clock)
        identity=bound.authorized_identity(credential,workspace,scope,'get')
        def current_source(ref):
            try:
                return bound.get_record(credential,workspace,scope,ref.record_id,
                                        expected_identity=identity,existing_only=True)
            except (IsolationError,sqlite3.Error):
                raise AccessDenied('existing current source unavailable') from None
        purpose='cal_attributed_quote_review' if candidate.kind=='attributed_emotion_quote' else 'cal_staging_review'
        checksum=candidate_digest(candidate,history)
        def admit():
            p=self.authorize_stage(identity,pin[0],checksum,purpose)
            if (type(p) is not StagingPermit or (p.principal,p.workspace,p.scope)!=(identity.principal,identity.workspace,identity.scope)
                or (p.issuer,p.subject)!=pin[0] or p.candidate_sha256!=checksum or p.purpose!=purpose or p.revoked is not False):raise AccessDenied('exact current stage permit required')
            try:text(p.consent_ref,256);finite(p.severity_floor,0,10);finite(p.expires_at,0,1e12)
            except ValueError as exc:raise AccessDenied('valid exact stage permit required') from exc
            if type(p.unresolved_conflict) is not bool:raise AccessDenied('strict conflict binding required')
            if p.credible_harm is not None and type(p.credible_harm) is not bool:raise AccessDenied('strict permit harm binding required')
            now=self.access.clock();finite(now,0,1e12)
            if p.expires_at<=now:raise AccessDenied('stage permit expired')
            return p
        permit=admit();severity=max(candidate.severity,permit.severity_floor)
        requires_review=severity>0 or candidate.credible_harm is not False or permit.credible_harm is not False or bool(candidate.conflict_refs) or permit.unresolved_conflict
        excluded=candidate.kind in EXCLUDED
        citations=[];rows=[];attribution=None
        if not excluded:
            if not candidate.sources:raise ValueError('exact source citations required')
            for ref in candidate.sources:
                row=current_source(ref)
                if row is None or row['revision_id']!=ref.revision_id or row['content_sha256']!=ref.content_sha256:raise AccessDenied('source missing, changed or stale')
                if candidate.kind=='attributed_emotion_quote':
                    value=json.loads(row['value'],object_pairs_hook=strict_object)
                    if type(value) is not dict or set(value)!={'format','attribution_ref','quote'} or value['format']!='loci.attributed_quote.v1' or value['attribution_ref']!=candidate.attribution_ref or value['quote']!=ref.quote or candidate.statement!=ref.quote:raise ValueError('exact source-attributed quotation required')
                    text(candidate.attribution_ref,256);attribution=candidate.attribution_ref
                elif ref.quote not in row['value']:
                    # JSON escaping in completed-stream sources must not erase
                    # literal Unicode/quoted evidence. Integrity is checked again;
                    # this creates no consent, paraphrase or model-truth shortcut.
                    from .stream_relevance import decode_stream_record
                    try:
                        decoded=decode_stream_record(row,identity,occurred_at=0)
                    except (ValueError,KeyError,TypeError):
                        raise ValueError('quoted evidence not present') from None
                    if ref.quote not in decoded.text:raise ValueError('quoted evidence not present')
                citations.append({'record_id':ref.record_id,'revision_id':ref.revision_id,'content_sha256':ref.content_sha256,'quote':ref.quote});rows.append(row)
            if candidate.kind=='source_quote' and candidate.statement not in [r.quote for r in candidate.sources]:raise ValueError('observation must remain literal source quotation')
            if candidate.kind in HYPOTHESES:
                if not candidate.alternatives or not candidate.falsification_test or not candidate.proposed_experiment:raise ValueError('alternative, falsification and proposed experiment required')
                terms=[candidate.statement,*candidate.alternatives,candidate.falsification_test,candidate.proposed_experiment]
                if len({normalized(x) for x in terms})!=len(terms):raise ValueError('self-confirming/parroting proposal')
        # Read exact current refs again after external callbacks; no older fallback.
        current=admit()
        if current!=permit:raise AccessDenied('stage permit changed')
        for ref,row in zip(candidate.sources,rows):
            latest=current_source(ref)
            if latest is None or any(latest[k]!=row[k] for k in ('revision_id','content_sha256','value')):raise AccessDenied('source changed during staging')
        if admit()!=permit:raise AccessDenied('stage permit changed')
        if bound.authorized_identity(credential,workspace,scope,'get')!=identity:raise AccessDenied('identity changed')
        if admit()!=permit:raise AccessDenied('stage permit changed after final policy lookup')
        now=self.access.clock();finite(now,0,1e12)
        if now>=permit.expires_at:raise AccessDenied('stage permit expired before release')
        route='human_review_before_learning' if requires_review else ('outside_canonical_learning' if excluded or candidate.kind=='attributed_emotion_quote' else ('defer_unrelated_candidate' if candidate.relevance==0 else 'candidate_review'))
        return {'format':'loci.cal-stage.v1','candidate_sha256':checksum,'identity_key':identity.key,'route':route,'preference':preference,'task_id':candidate.task_id,'asserted_task_relevance':candidate.relevance,'kind':candidate.kind,'excluded_from_learning':excluded or candidate.kind=='attributed_emotion_quote','unresolved_conflict':bool(candidate.conflict_refs) or permit.unresolved_conflict,'severity_floor_applied':severity,'requires_human_review':requires_review,'source_citations':citations,'statement':None if excluded else candidate.statement,'attribution_ref':attribution,'epistemic_status':'hypothesis_or_attributed_quote_only','alternatives':candidate.alternatives if candidate.kind in HYPOTHESES else (),'falsification_test':candidate.falsification_test if candidate.kind in HYPOTHESES else None,'proposed_experiment':candidate.proposed_experiment if candidate.kind in HYPOTHESES else None,'depth':depth,'persisted':False,'research_started':False,'experiment_authorized':False,'fact_promotion':False,'weight_or_policy_update':False,'authorization_granted':False,'production_admission':False}
