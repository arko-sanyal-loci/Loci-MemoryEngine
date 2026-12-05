"""Pure embedding relevance arithmetic; no truth/confidence/permission inference.

Adapters must supply authorized current-version candidates and pinned compatible
query/document vectors. The fitted monotone map is a relevance score for the
labelled development distribution, not a person's correctness probability.
"""
from dataclasses import dataclass
import math
import re


def _finite(value, name):
    if type(value) not in (int, float):
        raise ValueError(f'{name} must be finite numeric')
    try:
        result=float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must be finite numeric') from exc
    if not math.isfinite(result):
        raise ValueError(f'{name} must be finite numeric')
    return result


def normalized_embedding(values):
    """Stable unit vector for request-local reuse; no persistent/shared cache.

    Preparation performs the same strict finite-component and nonzero checks as
    cosine_similarity. Vector-space/model and authorization binding remain external.
    """
    if not isinstance(values,(tuple,list)) or not values:
        raise ValueError('nonempty vector required')
    values=[_finite(v,'vector component') for v in values]
    scale=max(abs(v) for v in values)
    if not scale:raise ValueError('zero vector has no cosine similarity')
    values=[v/scale for v in values]
    norm=math.sqrt(math.fsum(v*v for v in values))
    return tuple(v/norm for v in values)


def cosine_similarity(left, right):
    if not isinstance(left,(tuple,list)) or not isinstance(right,(tuple,list)) or not left or len(left)!=len(right):
        raise ValueError('nonempty equal-dimensional vectors required')
    a,b=normalized_embedding(left),normalized_embedding(right)
    return max(-1.0,min(1.0,math.fsum(x*y for x,y in zip(a,b))))


@dataclass(frozen=True)
class CosineRelevanceMap:
    slope: float
    intercept: float

    def __post_init__(self):
        if _finite(self.slope,'slope')<0:raise ValueError('monotone nonnegative slope required')
        _finite(self.intercept,'intercept')

    def score(self, cosine):
        cosine=_finite(cosine,'cosine')
        if not -1<=cosine<=1:raise ValueError('cosine outside [-1,1]')
        z=self.slope*cosine+self.intercept
        if not math.isfinite(z):raise ValueError('mapping overflow')
        if z>=0:value=1/(1+math.exp(-z))
        else:
            e=math.exp(z);value=e/(1+e)
        return max(math.nextafter(0.0,1.0),min(math.nextafter(1.0,0.0),value))


def fit_cosine_map(pairs, *, steps=600, learning_rate=.2, l2=.001):
    """Fit only supplied development (cosine, binary relevance) labels.

    Nonnegative slope preserves cosine ordering. Does not improve ranking by
    itself; this fits a score scale and needs independent calibration evidence.
    """
    if type(steps) is not int or not 1<=steps<=10000:raise ValueError('bounded steps required')
    rate=_finite(learning_rate,'learning_rate');penalty=_finite(l2,'l2')
    if not 0<rate<=1 or penalty<0:raise ValueError('invalid optimizer options')
    data=list(pairs)
    if not data:raise ValueError('development pairs required')
    for x,y in data:
        x=_finite(x,'cosine')
        if not -1<=x<=1 or type(y) is not int or y not in (0,1):raise ValueError('cosine and binary label required')
    if {y for _,y in data}!={0,1}:raise ValueError('both relevance classes required')
    a,b=1.0,0.0
    for _ in range(steps):
        model=CosineRelevanceMap(a,b)
        errors=[(model.score(x)-y,x) for x,y in data]
        da=math.fsum(e*x for e,x in errors)/len(data)+penalty*a
        db=math.fsum(e for e,_ in errors)/len(data)
        a=max(0.0,a-rate*da);b-=rate*db
    return CosineRelevanceMap(a,b)


_QUERY_STOP = frozenset("a an the is are was were what which who how do does did i my me we our you your to of for in on at and or it this that have has be been latest current updated update now".split())


def lexical_overlap(query, text):
    if type(query) is not str or type(text) is not str:raise ValueError('query and text strings required')
    words=set(re.findall(r"\w+",query.casefold()))-_QUERY_STOP
    return len(words & set(re.findall(r"\w+",text.casefold()))) / len(words) if words else 0.0


def nomic_task_input(text, *, task):
    """Explicit input scheme; existing unprefixed indexes require re-embedding.

    Caller must keep model digest, dimensions and task-prefix version with the
    canonical index. This pure formatter does not authorize or send any text.
    """
    if type(text) is not str or task not in ('search_query','search_document'):
        raise ValueError('text and explicit query/document task required')
    return task+': '+text
