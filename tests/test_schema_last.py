import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock

from image_mac.controller import Selector, feedback_history
from image_mac.ordered import lane_request, ordered_context
from image_mac.prompts import LANES, REVIEW
from image_mac.wire import Wire
from runner.task_instructions import get_task_instruction


def tool(text, image):
    fn = dict(name='ocr', arguments=json.dumps(dict(image=image)))
    return dict(content=text, tool_calls=[dict(function=fn)]), 'tool_calls'


TOOLS = [dict(function=dict(name='ocr', parameters={'type': 'object'}))]
ABSTAIN = (dict(content='NO_ALTERNATIVE'), 'stop')


class Ordered(unittest.TestCase):
    def test_question_and_reviews_are_transient(self):
        question = 'Read the panel.\n\n' + get_task_instruction('multi-choice')
        first = dict(role='user', content=[dict(type='image'), dict(type='text', text=question)])
        history = [first]
        for i in range(3):
            history.extend([dict(role='assistant', content=f'intent {i}'),
                            dict(role='tool', content='OK', tool_call_id=str(i)),
                            dict(role='user', content=f'image {i}')])
        reviewed = feedback_history(history, [(str(i),dict(score=i-1)) for i in range(3)])
        out = ordered_context([dict(role='system',content='Tools'),*reviewed])
        self.assertEqual(out[1]['content'][1]['text'],'Read the panel.')
        self.assertEqual(first['content'][1]['text'], question)
        self.assertEqual(len(history),10)
        self.assertEqual(sum(REVIEW in str(m) for m in out),2)
        self.assertNotIn('"score":-1',str(out))
        self.assertEqual(out[-2]['content'],'image 2')
        self.assertIn('"score":1',out[-1]['content'])
        # Recovery with no review occupies one slot, without bringing back older reviews.
        recovered=feedback_history(history,[('0',dict(score=-1)),('1',dict(score=1)),('2',None)])
        self.assertEqual(sum(REVIEW in str(m) for m in recovered),1)

    def test_selected_text_and_lanes(self):
        wire = Mock()
        wire.generation = AsyncMock(side_effect=[
            tool('Read it.','img_0'),tool('Check crop.','img_1'),tool('Duplicate.','img_1'),
            ABSTAIN,ABSTAIN,ABSTAIN])
        wire.logits = AsyncMock(return_value=[-.5,-.1])
        s = Selector(wire,'v3-lanes',42,'sample','Read?','AB','examples')
        s.grade = AsyncMock(return_value={'evidence':dict(score=1),'consistency':dict(score=1)})
        action, _ = asyncio.run(s.choose([],[],TOOLS,2,18))
        self.assertEqual(action['args']['image'],'img_1')
        self.assertEqual(s.selected_text,'Check crop.')
        self.assertNotIn('Check crop.',str(s.grade.await_args_list))
        self.assertNotIn('Duplicate.',str(wire.logits.await_args))
        prompts=[c.args[0][-1]['content'] for c in wire.generation.await_args_list]
        self.assertNotIn('NO_ALTERNATIVE',prompts[0])
        self.assertNotIn('During the first 8 action steps',str(prompts))
        self.assertNotIn('During the first 8 action steps',str(wire.logits.await_args))
        for hint,prompt in zip(LANES,prompts[1:],strict=True):
            self.assertIn(hint,prompt)
            self.assertTrue(prompt.endswith('NO_ALTERNATIVE'))
            self.assertNotIn('Read it.',prompt)
        self.assertNotIn('During the first 8 action steps',lane_request(8,0,[]))

    def test_recovery_tracks_exact_feedback(self):
        wire = Mock()
        wire.generation = AsyncMock(side_effect=[
            (dict(content='Answer: B'),'stop'), (dict(content='malformed'),'stop'),
            ABSTAIN,ABSTAIN,ABSTAIN,ABSTAIN,tool('Read the text.','img_1')])
        s = Selector(wire,'v3-lanes',42,'sample','Read?','AB','examples')
        s.grade = AsyncMock(return_value={'sufficiency':dict(score=-1,evaluation='Missing text.',suggestion='Try OCR.')})
        action,review=asyncio.run(s.choose([],[],TOOLS,1,19))
        self.assertEqual((action['tool'],review,s.selected_text),('ocr',None,'Read the text.'))
        m,t=wire.generation.await_args.args[:2]
        self.assertEqual((t,s.grade.await_count),(.5,1))
        self.assertNotIn('During the first 8 action steps',str(m))
        for field in ('Expected one standalone Answer: option','Missing text.','Try OCR.','## Response format'):
            self.assertIn(field,m[-1]['content'])
        self.assertNotIn('3. Decline',m[-1]['content'])

    def test_unmodified_server_rejected(self):
        w=Wire('http://localhost:8000/v1','test',Mock())
        w.post=AsyncMock(return_value={'tokens':[1,2]})
        with self.assertRaisesRegex(ValueError,'schema-last template'):
            asyncio.run(w.verify_ordered_template())
        asyncio.run(w.http.aclose())
