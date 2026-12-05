"""Isolated proxy tests: all backend requests mocked, no weights/services needed."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).with_name('proxy.py')
        spec = importlib.util.spec_from_file_location('isolated_loci_proxy', path)
        cls.proxy = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.proxy
        with patch('dotenv.load_dotenv'), patch.dict(os.environ, {
                'LOCI_PROXY_CONFIG': '/nonexistent/synthetic-only.yaml',
                'LOCI_API_KEY': 'synthetic-key'}):
            spec.loader.exec_module(cls.proxy)

    def setUp(self):
        self.seen = []
        self.result = {'embeddings': [[1.0, 0.0], [0.0, 1.0]]}
        test = self

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return test.result

        class Client:
            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def post(self, url, **kwargs):
                test.seen.append((url, kwargs['json']))
                return Response()

        self.mock = patch.object(self.proxy.httpx, 'AsyncClient', Client)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.client = TestClient(self.proxy.app)
        self.addCleanup(self.client.close)

    def post(self, body, headers=None):
        return self.client.post('/v1/embeddings', json=body,
                                headers=headers if headers is not None else
                                {'Authorization': 'Bearer synthetic-key'})

    def test_blank_key_denies_before_backend(self):
        with patch.object(self.proxy, 'API_KEY', ''):
            self.assertEqual(self.post({'input': ['a', 'b']}).status_code, 503)
            for path in ('/v1/chat/completions', '/v1/completions'):
                self.assertEqual(self.client.post(path, json={}).status_code, 503)
            self.assertEqual(self.client.get('/v1/models').status_code, 503)
        self.assertEqual(self.seen, [])

    def test_auth_missing_and_wrong(self):
        for headers, code in (({}, 401), ({'Authorization': 'Bearer wrong'}, 403)):
            with self.subTest(headers=headers):
                self.assertEqual(self.post({'input': ['a', 'b']}, headers).status_code, code)
        self.assertEqual(self.seen, [])

    def test_batch_order_and_indices(self):
        r = self.post({'input': ['search_document: alpha', 'search_document: beta']})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x['index'] for x in r.json()['data']], [0, 1])
        url, body = self.seen[0]
        self.assertTrue(url.endswith('/api/embed'))
        self.assertEqual(body, {'model': 'nomic-embed-text:v1.5',
                               'input': ['search_document: alpha', 'search_document: beta'],
                               'truncate': False})
        self.assertEqual([x['embedding'] for x in r.json()['data']], self.result['embeddings'])

    def test_single_text(self):
        self.result = {'embeddings': [[1.0]]}
        self.assertEqual(self.post({'input': 'search_query: alpha'}).status_code, 200)
        self.assertEqual(self.seen[0][1]['input'], ['search_query: alpha'])

    def test_invalid_inputs_rejected_without_backend(self):
        for body in ([], {}, {'input': []}, {'input': ['']}, {'input': [1]},
                     {'input': ['a'] * 65}, {'input': 'a', 'model': None}):
            with self.subTest(body=body):
                self.assertEqual(self.post(body).status_code, 422)
        self.assertEqual(self.seen, [])

    def test_input_size(self):
        self.assertEqual(self.post({'input': 'a' * 65537}).status_code, 413)
        self.assertEqual(self.seen, [])

    def test_incomplete_or_invalid_vectors(self):
        for value in ({}, {'embeddings': [[]]}, {'embeddings': [[1.0]]},
                      {'embeddings': [[1.0], [1.0, 2.0]]},
                      {'embeddings': [[True], [1.0]]},
                      {'embeddings': [[float('nan')], [1.0]]}):
            with self.subTest(value=value):
                self.result = value
                self.assertEqual(self.post({'input': ['a', 'b']}).status_code, 502)

    def test_backend_exception_has_no_partial_success(self):
        import httpx
        for error in (httpx.ReadTimeout('synthetic'), ValueError('synthetic invalid JSON')):
            async def fail(*args, **kwargs):
                raise error
            with self.subTest(error=type(error).__name__), patch.object(
                    self.proxy.httpx.AsyncClient, 'post', fail):
                self.assertEqual(self.post({'input': ['a', 'b']}).status_code, 502)


if __name__ == '__main__':
    unittest.main()
