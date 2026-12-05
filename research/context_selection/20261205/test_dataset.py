import collections
import json
import unittest
from pathlib import Path
from make_dataset import build, encoded, DOMAINS


class DatasetTests(unittest.TestCase):
    def test_reproducible_contract(self):
        data, gold = build()
        self.assertEqual(build(), (data, gold))
        self.assertEqual(len(data), 64)
        self.assertEqual(len(gold), 64)
        self.assertEqual(set(gold), {c['id'] for c in data})
        for name, obj in [('dataset.json', data), ('gold.json', gold)]:
            self.assertEqual((Path(__file__).parent/name).read_bytes(), encoded(obj))
        for c in data:
            self.assertEqual(set(c), {'id','domain','query','fields','notes'})
            self.assertIn(c['domain'], DOMAINS)

    def test_unique_support_and_no_query_answer_leak(self):
        data, gold = build()
        for case in data:
            answer = gold[case['id']]
            self.assertEqual(len(case['notes']), 6)
            notes = {n['id']: n['text'] for n in case['notes']}
            self.assertEqual(len(notes), 6)
            self.assertEqual(set(case['fields']), set(answer))
            self.assertIn(len(answer), (1,2,3))
            self.assertEqual(len({v['source'] for v in answer.values()}), len(answer))
            for key, pair in answer.items():
                self.assertEqual(set(pair), {'value','source'})
                value, source = pair['value'], pair['source']
                self.assertIs(type(value), str)
                self.assertIn(source, notes)
                self.assertNotIn(value, case['query'])
                self.assertNotIn(source, case['query'])
                matches = [sid for sid,text in notes.items() if f' is {value}.' in text]
                self.assertEqual(matches, [source])
                target = notes[source].split(' record for ',1)[1].split('.',1)[0]
                self.assertIn(target, case['query'])
                self.assertIn(f'for {target} is {value}.', notes[source])

    def test_position_and_fact_variation_without_balance_requirement(self):
        data, gold = build()
        positions, facts, counts = set(), set(), set()
        for case in data:
            answer = gold[case['id']]
            support = {v['source'] for v in answer.values()}
            positions.update(i for i,n in enumerate(case['notes']) if n['id'] in support)
            facts.add(json.dumps({k:v['value'] for k,v in answer.items()},sort_keys=True))
            counts.add(len(answer))
        self.assertEqual(positions, set(range(6)))
        self.assertGreater(len(facts), 60)
        self.assertEqual(counts, {1,2,3})
        print('Actual domains:',dict(collections.Counter(c['domain'] for c in data)))
        print('Actual field counts:',dict(collections.Counter(len(c['fields']) for c in data)))


if __name__ == '__main__': unittest.main()
