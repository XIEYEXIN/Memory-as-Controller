import unittest

from image_mac.controller import ANSWER, feedback_history, native_action, observations, trigger, value
from image_mac.wire import stable_seed


class ImageDecisions(unittest.TestCase):
    def test_multiple_calls_never_enter_the_pool_or_recovery(self):
        fn = {'name': 'crop', 'parameters': {'type': 'object'}}
        calls = [dict(id=str(i), function=dict(name='crop', arguments='{}')) for i in range(2)]
        message = dict(role='assistant', content='', tool_calls=calls)
        for dispatch in (True, False):
            with self.assertRaisesRegex(ValueError, 'Exactly one'):
                native_action(message, {'crop': fn}, 'AB', 2, dispatch=dispatch)
            for malformed in (dict(content="Answer: A",tool_calls=calls[:1]),
                              dict(content="Answer: A\nAnswer: B"),
                              dict(content="NO_ALTERNATIVE\nAnswer: B")):
                with self.assertRaises(ValueError):
                    native_action(malformed, {'crop':fn}, 'AB', 2, dispatch=dispatch)
        with self.assertRaises(ValueError):
            native_action(message, {'crop': fn}, 'AB', 1)
        mixed = [calls[0], dict(id='1',function=dict(name=ANSWER, arguments='{"answer":"A"}'))]
        with self.assertRaisesRegex(ValueError, 'Exactly one'):
            native_action(dict(tool_calls=mixed), {'crop': fn}, 'AB', 2)
        history = [message, dict(role='tool', tool_call_id='0', content='img_1'),
                   dict(role='tool', tool_call_id='1', content='An error occurred when calling tool crop')]
        a, b = observations(history)
        self.assertEqual(a['group'], b['group'])
        self.assertTrue(a['success'])
        self.assertFalse(b['success'])
        self.assertEqual([a['call'], b['call']], [dict(tool='crop', args={})]*2)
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


    def test_lanes_continue_past_abstention_and_use_base_on_equal_s(self):
        import asyncio
        from unittest.mock import AsyncMock, Mock
        from image_mac import prompts
        from image_mac.controller import Selector
        wire = Mock()
        wire.generation = AsyncMock(side_effect=[
            ({'content': 'Answer: '+c if c else 'NO_ALTERNATIVE'}, 'stop')
            for c in ('A', '', 'B', 'B', 'C', 'D')])
        wire.logits = AsyncMock(return_value=[-.8,-.1,-.3,-.4])
        selector = Selector(wire, 'v3-lanes', 42, 'sample', 'Question?', 'ABCD', 'examples')
        selector.grade = AsyncMock(return_value={'sufficiency': {'score': 1}})
        action, _ = asyncio.run(selector.choose([], [], [], 0, 20))
        self.assertEqual(action['args']['answer'], 'B')
        self.assertEqual(selector.grade.await_count, 4)
        self.assertEqual([c.args[1] for c in wire.generation.call_args_list], [0,1,1,1,1,1])
        for hint, call in zip(prompts.LANES, wire.generation.call_args_list[1:]):
            self.assertIn(hint, call.args[0][-1]['content'])

    def test_multiple_calls_rejected_even_in_repair(self):
        import asyncio
        from unittest.mock import AsyncMock, Mock
        from image_mac.controller import InvalidAction, Selector
        fn = dict(name='crop', parameters={'type':'object'})
        reply = dict(content='', tool_calls=[dict(function=dict(name='crop',arguments='{}'))]*2)
        for mode in ('v3-lanes','v3-fixed','v3-program-g','v3-joint-n','v3-stop'):
            wire = Mock()
            wire.generation = AsyncMock(return_value=(reply,'tool_calls'))
            sel = Selector(wire,mode,42,'qid','Question','AB','examples')
            with self.assertRaisesRegex(InvalidAction, 'Exactly one'):
                asyncio.run(sel.choose([],[],[dict(function=fn)],0,20))
            self.assertEqual(wire.generation.await_count,7)
            wire.logits.assert_not_called()
