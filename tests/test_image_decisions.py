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
    def test_grounded_review_resolves_actual_option_without_examples(self):
        import asyncio
        import json
        from unittest.mock import AsyncMock, Mock
        from image_mac.controller import Selector
        row=dict(score=0,evaluation='Only a crop reference is available.',suggestion='Check the relevant crop.')
        for review in ('original','grounded'):
            wire=Mock()
            wire.generation=AsyncMock(return_value=({'content':json.dumps(row)},'stop'))
            selector=Selector(wire,'trial',42,'id','Question?', 'AB','Reference example',
                              review=review,option_text={'A':'Left','B':'Right'})
            asyncio.run(selector.grade({'tool':ANSWER,'args':{'answer':'B'}},{},[],0,20,'normal',0))
            system,user=wire.generation.call_args.args[0]
            state=json.loads(user['content'])
            self.assertEqual('Reference example' in system['content'],review=='original')
            self.assertEqual(state.get('submitted_option_text'),'Right' if review=='grounded' else None)

    def test_anchor_only_changes_an_observed_terminal_tie(self):
        from image_mac.policies import decision
        calls=[{'tool':ANSWER}]*2
        g=lambda val: {'sufficiency':{'score':val}}
        self.assertEqual(decision(calls,[0,.1],[g(0),g(0)],'anchor')[1],0)
        self.assertEqual(decision(calls,[0,.1],[g(0),g(1)],'anchor')[1],1)
        self.assertEqual(decision(calls,[0,.1],[{},{}],'anchor')[1],1)

    def test_type_centering_only_removes_between_class_base_offsets(self):
        from image_mac.policies import decision
        tools=[{'tool':'crop'},{'tool':'ocr'}]
        g=[{'evidence':{'score':1}},{'evidence':{'score':1}}]
        self.assertEqual(decision(tools,[-.6,-.4],g,'linear'),decision(tools,[-.6,-.4],g,'typecenter'))
        calls=[{'tool':ANSWER},*tools]
        grades=[{'sufficiency':{'score':1}},*g]
        self.assertEqual(decision(calls,[-2,-.6,-.4],grades,'linear')[1],2)
        out,ix=decision(calls,[-2,-.6,-.4],grades,'typecenter')
        self.assertEqual(ix,0)
        self.assertEqual(out[0],out[2])
        self.assertAlmostEqual(out[2]-out[1],.2)

    def test_batch_schema_respects_tool_group_budget(self):
        import jsonschema
        from image_mac.policies import batch_schema
        schemas={'ocr':{'parameters':{'type':'object','required':['image'],'properties':{'image':{'type':'string'}}}}}
        call={'tool':'ocr','args':{'image':'img_0'}}
        data={'actions':[{'tool':'ToolGroup','args':{'calls':[call,call]}}]}
        for remaining in (1,2):
            validator=jsonschema.Draft202012Validator(batch_schema(schemas,'AB',remaining)['json_schema']['schema'])
            self.assertEqual(validator.is_valid(data),remaining==2)
            self.assertFalse(validator.is_valid({'actions':[call]*5}))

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
