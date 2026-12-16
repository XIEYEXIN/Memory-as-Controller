import json
import unittest
from unittest.mock import Mock

from image_mac.controller import Selector, observations, feedback_history
from image_mac.review_history import project, execution_status
from image_mac.wire import canonical


def image(key):
    return dict(type='image_url', image_url={'url':key})


def assistant(*ids):
    return dict(role='assistant',content='PRIVATE_PLAN',tool_calls=[
        dict(id=k,function=dict(name='ocr' if k=='d' else 'crop',
                                arguments=canonical(dict(image='img_0')))) for k in ids])


def result(key,text):
    return dict(role='tool', tool_call_id=key, content=text)


class History(unittest.IsolatedAsyncioTestCase):
    async def test_evidence_and_system_feedback_are_separate(self):
        a,b=image('ATTACH_A'),image('ATTACH_B')
        h=[dict(role='user',content=[image('ORIGINAL'),dict(type='text',text='Question')]),
           assistant('a','b'),
           result('a','Generated img_1: RESULT_A'),
           dict(role='user',content=[a,dict(type='text',text='img_1: RESULT_A')]),
           result('b','Error: invalid box'),
           assistant('c'),result('c','Generated img_2: RESULT_B'),
           dict(role='user',content=[b]),
           assistant('d'),result('d','Extracted text: RESULT_D'),
           dict(role='user',content='The previous action failed because the response reached the generation length limit.')]
        reviews=[('b',{'evaluation':'PRIVATE_REVIEW'}),('c',{'score':1})]
        ctx=[dict(role='system',content='PRIVATE_PROMPT'),*feedback_history(h,reviews)]
        statuses=[execution_status(x) for x in [
            {'output_image':1},{'error':'invalid box'},{'output_image':2},
            {'extracted text':'RESULT_D','warning':'low resolution'}]]
        view=project(observations(h,with_ids=True),ctx,statuses)
        captured={}
        async def generation(m,t,seed,budget,stage,**kw):
            captured[stage]=m
            return {'content':canonical(dict(score=0,evaluation='Check this.',suggestion='Inspect again.'))},'stop'
        wire=Mock(generation=generation)
        sel=Selector(wire,'v3-lanes',42,'qid','Question','AB','Example')
        for call in [dict(tool='ocr',args={'image':'img_0'}),dict(tool='ReturnAnswer',args={'answer':'B'})]:
            await sel.grade(call,{'ocr':{'name':'ocr'}},view,4,16,'normal',0)
        for axis in ['evidence','sufficiency']:
            m=captured[axis]
            body=m[1]['content']
            self.assertEqual(body[:-1],[h[0]['content'][0],a,b])
            self.assertEqual(json.loads(body[-1]['text'])['original_image_count'],1)
            info=json.loads(body[-1]['text'])['information']
            self.assertEqual([r['step'] for r in info],[1,3,4])
            self.assertEqual([r.get('attachments') for r in info],[[2],[3],None])
            self.assertIn('RESULT_D',str(info))
            self.assertNotIn('invalid box',str(m))
            self.assertNotIn('generation length limit',str(m))
        g=captured['consistency'][1]['content']
        self.assertEqual(g[:-1],[h[0]['content'][0]])
        g=g[-1]['text']
        state=json.loads(g)
        self.assertEqual(state['original_image_count'],1)
        self.assertEqual(state['prior_identical_steps'],[4])
        self.assertEqual(state['available_image_ids'],['img_0','img_1','img_2'])
        self.assertEqual([r['group'] for r in state['history']],[1,1,3,4])
        self.assertEqual(state['history'][1]['error'],'invalid box')
        self.assertEqual(state['history'][3]['warning'],'low resolution')
        self.assertIn('generation length limit',g)
        for forbidden in ['observation','RESULT_', 'ATTACH_', 'image_url']:
            self.assertNotIn(forbidden,g)
        for forbidden in ('PRIVATE_', 'During the first 8 action steps'):
            self.assertNotIn(forbidden,str(captured))

    def test_only_completed_results(self):
        h=[assistant('x'),result('x','An error occurred when calling tool crop'),
           assistant('y'),result('y','Extracted text: ')]
        view=project(observations(h,with_ids=True),h,[])
        self.assertFalse(view.history[0]['success'])
        self.assertEqual([r['step'] for r in view.information],[2])
        self.assertIsInstance(view.evidence_content({}),str)
        self.assertEqual(project([],[],[]).information,[])
        with self.assertRaises(ValueError):
            project(observations(h,with_ids=True),h,[dict(success=True)])

    def test_two_originals_and_one_returned_image(self):
        a, b, crop = image('A'), image('B'), image('CROP')
        h = [dict(role='user', content=[a,dict(type='text',text='Question'),b]),
             assistant('a'), result('a','Generated img_2: crop'),
             dict(role='user', content=[crop])]
        ctx = [dict(role='system',content='System'), *h]
        view = project(observations(h,with_ids=True), ctx, [])
        self.assertEqual(view.available_image_ids, ['img_0','img_1','img_2'])
        for make, expected in ((view.evidence_content,[a,b,crop]), (view.diagnostic_content,[a,b]),
                               (view.evidence_content,[a,b,crop])):
            parts = make({})
            self.assertEqual(len(parts),len(expected)+1)
            for part, original in zip(parts,expected):
                self.assertIs(part,original)
            state = json.loads(parts[-1]['text'])
            self.assertEqual(state['original_image_count'],2)
            if len(expected)==3:
                self.assertEqual(state['information'][0]['attachments'],[3])
            else:
                self.assertNotIn('information',state)
        self.assertEqual(view.information[0]['attachments'],[1])
