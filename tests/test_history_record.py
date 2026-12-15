import copy
import unittest
from unittest.mock import Mock, AsyncMock

from image_mac.controller import Selector, feedback_history, observations
from image_mac.history_record import GUIDE, plan, planner_history
from image_mac.prompts import REVIEW, EARLY
from image_mac.review_history import project
from image_mac.wire import canonical


def call(i):
    return dict(id=i, function=dict(name='ocr', arguments=canonical({'image':'img_0'})))


class HistoryAblation(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tok = Mock()
        self.tok.encode = lambda s, add_special_tokens: s.split()
        self.history = [
            dict(role='user', content=[{'type':'image'}]),
            dict(role='assistant', content='Read it. A second sentence.', tool_calls=[call('a'),call('b')]),
            dict(role='tool', tool_call_id='a', content='Extracted text: '),
            dict(role='tool', tool_call_id='b', content='Error: missing file'),
        ]
        self.context = [dict(role='system', content='Tools'),
                        *feedback_history(self.history, [('b',{'score':1})])]

    def test_plan_and_record(self):
        self.assertFalse(plan('No period', self.tok))
        self.assertFalse(plan('word '*64+'end.', self.tok))
        self.assertTrue(plan('word '*63+'end.', self.tok))
        self.assertEqual(plan('Zoom by 1.5 times. More.', self.tok),
                         'Previous plan (unverified): Zoom by 1.5 times.')
        view = project(observations(self.history, with_ids=True), self.context, [])
        original = copy.deepcopy(self.context)
        messages = planner_history(self.context,view,self.tok)
        self.assertEqual(self.context, original)
        self.assertEqual(messages[2]['content'], 'Previous plan (unverified): Read it.')
        self.assertEqual(messages[2]['tool_calls'],self.context[2]['tool_calls'])
        self.assertEqual(messages[3:5], self.context[3:5])
        self.assertIn('[1] ocr on img_0 | OCR | empty',messages[-1]['content'])
        self.assertIn('[2] ocr on img_0 | failed',messages[-1]['content'])
        self.assertNotIn(REVIEW, str(messages))

    async def test_only_proposal_and_recovery_change(self):
        captured=[]
        for tok in (None,self.tok):
            wire = Mock()
            replies = [({'content':'Answer: B'}, 'stop'),({'content':'Answer: A'}, 'stop')]
            replies += [({'content':'NO_ALTERNATIVE'}, 'stop')]*4
            replies += [({'content':'Recovery plan.', 'tool_calls':[call('c')]},'tool_calls')]
            wire.generation = AsyncMock(side_effect=replies)
            wire.logits = AsyncMock(return_value=[-.1,-.2])
            s=Selector(wire,'v3-lanes',42,'qid','Read?','AB','examples',
                       schema_last=True, history_tokenizer=tok)
            s.grade=AsyncMock(return_value={'sufficiency':{'score':-1}})
            action,review=await s.choose(self.history,self.context,
                [dict(function=dict(name='ocr',parameters={'type':'object'}))],2,18)
            self.assertEqual((action['tool'],s.selected_text,review),('ocr','Recovery plan.',None))
            self.assertEqual(wire.generation.await_count,7)
            for request in wire.generation.await_args_list:
                text=''.join(str(m['content']) for m in request.args[0])
                self.assertNotIn(EARLY,text)
                self.assertEqual(text.count(GUIDE),int(bool(tok)))
                self.assertEqual(REVIEW in text,tok is None)
                self.assertEqual('A second sentence.' in text,tok is None)
            self.assertNotIn('Execution record:',str(wire.logits.await_args))
            self.assertIn(REVIEW,str(wire.logits.await_args))
            captured.append((wire.logits.await_args,s.grade.await_args_list))
        self.assertEqual(*captured)
