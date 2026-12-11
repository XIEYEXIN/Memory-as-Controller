import unittest

from image_mac.controller import ANSWER, feedback_history, native_action, observations, trigger, value
from image_mac.wire import stable_seed


class ImageDecisions(unittest.TestCase):
    def test_native_group_is_one_candidate(self):
        fn = {'name': 'crop', 'parameters': {'type': 'object'}}
        calls = [dict(id=str(i), function=dict(name='crop', arguments='{}')) for i in range(2)]
        message = dict(role='assistant', content='', tool_calls=calls)
        candidate = native_action(message, {'crop': fn}, 'AB', 2)
        self.assertEqual(candidate['tool'], 'ToolGroup')
        with self.assertRaises(ValueError):
            native_action(message, {'crop': fn}, 'AB', 1)
        history = [message, dict(role='tool', tool_call_id='0', content='img_1'),
                   dict(role='tool', tool_call_id='1', content='An error occurred when calling tool crop')]
        a, b = observations(history)
        self.assertEqual(a['group'], b['group'])
        self.assertTrue(a['success'])
        self.assertFalse(b['success'])
        self.assertEqual([a['call'], b['call']], candidate['args']['calls'])
        revised = feedback_history(history, [('1', {'evidence': None})])
        self.assertEqual(revised[:-1], history)
        self.assertEqual(revised[-1]['role'], 'user')

    def test_recovery_and_missing_axis(self):
        score = lambda n: {'score': n}
        scores = {'evidence': score(-1), 'consistency': None}
        self.assertEqual(value(scores), -1)
        self.assertIsNone(trigger([{'tool':'crop'}], [scores]))
        self.assertEqual(trigger([], []), 'no_legal_candidates')
        self.assertIsNotNone(trigger([{'tool': ANSWER}], [{'sufficiency': score(-1)}]))
        self.assertEqual(value({'sufficiency': None}), 0)

    def test_answer_and_seed(self):
        self.assertEqual(native_action({'content': 'Answer: (A)'}, {}, 'AB', 2)['args']['answer'], 'A')
        with self.assertRaises(ValueError):
            native_action({'content':'Answer: C'}, {}, 'AB', 1)
        self.assertEqual(stable_seed(42, 'q', 1), stable_seed(42, 'q', 1))
        self.assertNotEqual(stable_seed(42, 'q', 1), stable_seed(43, 'q', 1))


class SufficiencyPrompts(unittest.TestCase):
    def test_v3_basic_and_v4_examples_in_actual_request(self):
        import asyncio
        import json
        from unittest.mock import AsyncMock, Mock
        from image_mac.controller import Selector
        from image_mac import prompts

        for version in ('v3', 'v3-new', 'v4'):
            row = {'score': 0}
            if version == 'v3':
                row['reason'] = 'Visual evidence remains uncertain.'
            else:
                row.update(evaluation='Visual evidence remains uncertain.', suggestion='Inspect the target.')
            wire = Mock()
            wire.generation = AsyncMock(return_value=({'content': json.dumps(row)}, 'stop'))
            example = 'Other question?\n(A) Red\n(B) Blue\nCorrect answer: (B) Blue'
            s = Selector(wire, version, 42, 'id', 'Current question?', 'AB', example)
            asyncio.run(s.grade({'tool': ANSWER, 'args': {'answer': 'A'}}, {}, [], 0, 20, 'normal', 0))
            system, user = wire.generation.call_args.args[0]
            self.assertTrue(system['content'].startswith(prompts.S))
            self.assertEqual('Correct answer:' in system['content'], version != 'v3')
            self.assertNotIn('closest alternative', system['content'])
            self.assertNotIn('Correct answer:', user['content'])
            self.assertEqual(json.loads(user['content'])['question'], 'Current question?')

    def test_new_v3_native_proposal_and_ungraded_recovery(self):
        import asyncio
        from unittest.mock import AsyncMock, Mock
        from image_mac.controller import Selector

        wire = Mock()
        wire.generation = AsyncMock(side_effect=[
            ({'content': 'Answer: A'}, 'stop'),
            ({'content': 'NO_ALTERNATIVE'}, 'stop'),
            ({'content': 'Answer: B'}, 'stop'),
        ])
        selector = Selector(wire, 'v3-new', 42, 'id', 'Question?', 'AB', 'examples')
        selector.grade = AsyncMock(return_value={'sufficiency': {'score': -1}})
        action, review = asyncio.run(selector.choose([], [], [], 0, 20))
        self.assertEqual(action['args']['answer'], 'B')
        self.assertIsNone(review)
        self.assertEqual([c.args[1] for c in wire.generation.call_args_list], [0, 1, 0.5])
        self.assertEqual(selector.grade.await_count, 1)
