"""Numerical edge cases and request-local preparation, not quality tuning."""
import math
import unittest
from unittest.mock import patch

from loci_engine.semantic_relevance import normalized_embedding,cosine_similarity
from loci_engine import stream_relevance
from tests import test_stream_relevance as fixtures


class StreamVectorPreparationTests(unittest.TestCase):
    def test_finite_nonzero_extremes_and_direction(self):
        for v in ([1e308,-1e308],[5e-324,-5e-324],[3,4]):
            u=normalized_embedding(v);self.assertAlmostEqual(math.fsum(x*x for x in u),1)
            self.assertAlmostEqual(cosine_similarity(v,v),1)
            self.assertAlmostEqual(cosine_similarity(v,[-x for x in v]),-1)
        for v in ([],[0,0],[True,1],[float('nan')],[float('inf')],['1'],[10**10000]):
            with self.subTest(type=type(v).__name__),self.assertRaises(ValueError):normalized_embedding(v)

    def test_vectors_are_prepared_once_per_request_and_not_cached_across_requests(self):
        f=fixtures.StreamRelevanceTests();f.setUp()
        points=stream_relevance.extract_points((f.source,),identity=f.identity);v=f.vectors(points)
        original=stream_relevance.normalized_embedding
        with patch.object(stream_relevance,'normalized_embedding',wraps=original) as prepare:
            a=stream_relevance.plan_recall('care schedule',points,**v)
            expected=1+len(points)+len(stream_relevance.CATEGORIES)
            self.assertEqual(prepare.call_count,expected)
            b=stream_relevance.plan_recall('care schedule',points,**v)
            self.assertEqual(prepare.call_count,2*expected);self.assertEqual(a,b)
        # A mutation must be observed on the next call, never hidden by a cache.
        first=points[0]['id'];v['point_vectors'][first]=[0.,0.,0.,0.,0.]
        with self.assertRaises(ValueError):stream_relevance.plan_recall('care schedule',points,**v)
