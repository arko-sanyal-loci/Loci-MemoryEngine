"""Derived-index identity/scheme consistency, never identity or consent proof."""
from dataclasses import dataclass
import json
import re
from .tenant_storage import Identity


@dataclass(frozen=True)
class VectorIndexManifest:
    identity: Identity
    model: str
    digest: str
    dimensions: int
    query_prefix: str
    document_prefix: str
    scheme: str

    def __post_init__(self):
        if type(self.identity) is not Identity:
            raise ValueError('exact trusted application identity required')
        if (type(self.model) is not str
                or not re.fullmatch(r'[\w./-]+:[\w.-]+',self.model)
                or 'cloud' in self.model.lower()):
            raise ValueError('explicit local model tag required')
        if type(self.digest) is not str or not re.fullmatch('[0-9a-f]{64}',self.digest):
            raise ValueError('complete model digest required')
        if type(self.dimensions) is not int or not 1<=self.dimensions<=8192:
            raise ValueError('bounded positive vector dimensions required')
        for value in (self.query_prefix,self.document_prefix,self.scheme):
            if type(value) is not str or len(value)>128 or any(ord(c)<32 for c in value):
                raise ValueError('bounded explicit input scheme required')
        if not self.scheme:
            raise ValueError('scheme version required')

    def canonical(self):
        return json.dumps({
            'schema_version':1,'identity':json.loads(self.identity.binding),
            'model':self.model,'digest':self.digest,'dimensions':self.dimensions,
            'query_prefix':self.query_prefix,'document_prefix':self.document_prefix,
            'scheme':self.scheme,'distance_metric':'l2','storage_dtype':'float32',
        },sort_keys=True,separators=(',',':'),ensure_ascii=True)


class IndexManifestMismatch(ValueError):
    """Refuse mismatched/unknown provenance; never silently relabel vectors."""
