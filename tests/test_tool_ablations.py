import json
import unittest
from collections import Counter
from unittest.mock import AsyncMock, Mock

from image_mac import joint_n, program_g
from image_mac.controller import Selector, adjustment, trigger
from image_mac.review_history import ReviewHistory
from image_mac.run import OFFLINE
from tool.base_tool import TOOL_REGISTRY

TOOLS = [dict(function=dict(name=name,parameters=TOOL_REGISTRY[name].parameters)) for name in OFFLINE]
SCHEMAS = {t['function']['name']:t['function'] for t in TOOLS}
CONTEXT = [dict(role='system',content='Tools'),dict(role='user',content=[dict(type='image')])]
SKIP = (dict(content='NO_ALTERNATIVE'),'stop')
ANSWER = (dict(content='Answer: A'),'stop')
WORDS = dict(evaluation='A detail is missing.',suggestion='Check this region.')


def proposal(name,**args):
    fn = dict(name=name,arguments=json.dumps(args))
    return dict(content='Plan for '+name+'.',tool_calls=[dict(function=fn)]),'tool_calls'


def item(i,level):
    return dict(candidate_id=str(i),level=level,**WORDS)


def batch(*items):
    return dict(content=json.dumps(dict(reviews=list(items)))),'stop'


class Tools(unittest.IsolatedAsyncioTestCase):
    def test_program_contracts(self):
        view = ReviewHistory(available_image_ids=['img_0','img_1'])
        for tool,args in [('ocr',dict(image='img_0',images=None)),
                          ('crop',dict(image='img_0',bbox_2d=[.1,.1,.1,.3])),
                          ('visualize_regions',dict(image='img_0',regions=[dict(bbox_2d=[0,0,2,1])])),
                          ('get_image2images_similarity',dict(image='img_0',other_images=['img_2'])),
                          ('get_text2images_similarity',dict(text='dog',images=[])),
                          ('localize_objects',dict(image='img_0',objects=[])),
                          ('calculator',dict(expression='1+'))]:
            with self.subTest(tool=tool), self.assertRaises(ValueError):
                program_g.validate(dict(tool=tool,args=args),view,SCHEMAS)
        program_g.validate(dict(tool='calculator',args=dict(expression='1/0')),view,SCHEMAS)  # no execution
        program_g.validate(dict(tool='crop',args=dict(image='img_1',bbox_2d=[0,0,1,1])),view,SCHEMAS)

    def test_one_retry_after_transient_only_and_whole_group(self):
        action = dict(tool='ocr',args=dict(image='img_0'))
        other = dict(tool='ocr',args=dict(image='img_1'))
        row = dict(step=1,group=1,call=action,success=False,error='Read timeout')
        view = ReviewHistory(history=[row],available_image_ids=['img_0','img_1'])
        program_g.validate(action,view,SCHEMAS)
        view.history.append(dict(row,group=2,step=2))
        with self.assertRaisesRegex(ValueError,'step 2'):
            program_g.validate(action,view,SCHEMAS)
        view.history[-1]['call'] = other
        with self.assertRaisesRegex(ValueError,'step 1'):
            program_g.validate(action,view,SCHEMAS)
        for success in (False,True):
            view.history = [dict(row,success=success,error='No text detected')]
            program_g.validate(other,view,SCHEMAS)
            with self.assertRaisesRegex(ValueError,'call 2'):
                program_g.validate(dict(tool='ToolGroup',args=dict(calls=[other,action])),view,SCHEMAS)
        with self.assertRaisesRegex(ValueError,'in this group'):
            program_g.validate(dict(tool='ToolGroup',args=dict(calls=[other,other])),view,SCHEMAS)

    async def simulate(self,mode,replies,*,batches=(),scores=None):
        self.requests=[]
        self.replies=iter(replies)
        batches=iter(batches)
        async def generation(m,temp,seed,budget,stage,**kw):
            self.requests.append((stage,m))
            if stage=='native_planner':
                return next(self.replies)
            if stage=='joint_evidence':
                return next(batches)
            return dict(content=json.dumps(dict(score=(scores or {}).get(stage,1),**WORDS))),'stop'
        self.wire=Mock(generation=generation,logits=AsyncMock(side_effect=lambda ctx,calls:[-.1]*len(calls)))
        self.sel=Selector(self.wire,mode,42,'q','Read?','AB','Independent examples.')
        result=await self.sel.choose([],CONTEXT,TOOLS,0,20)
        self.pool=next(c.kwargs for c in self.wire.emit.call_args_list if c.args[0]=='pool')
        self.counts=Counter(k for k,_ in self.requests)
        return result

    async def test_program_filters_before_base_and_preserves_plan(self):
        bad=proposal('ocr',image='img_7')
        ok=proposal('calculator',expression='1+2')
        action,review=await self.simulate('v3-program-g',[bad,ok,ANSWER,SKIP,SKIP,SKIP],
                                         scores={'sufficiency':0})
        self.assertEqual([c['tool'] for c in self.wire.logits.await_args.args[1]],['calculator','ReturnAnswer'])
        self.assertEqual(self.counts,dict(native_planner=6,evidence=1,sufficiency=1))
        self.assertEqual(self.pool['combined'],[1.9,-.1])
        self.assertEqual(set(review),{'evidence'})
        self.assertEqual(self.sel.selected_text,ok[0]['content'])
        self.assertIn('unavailable image ID',str(self.pool['checks']))

    async def test_program_empty_and_rejected_recovery(self):
        bad=proposal('crop',image='img_0',bbox_2d=[0,1,1,0])
        result=await self.simulate('v3-program-g',[bad]+[SKIP]*5+[ANSWER])
        self.assertEqual(result[0]['tool'],'ReturnAnswer')
        self.assertEqual(self.pool['recovery'],'no_legal_candidates')
        self.assertIn('bbox_2d',str(self.requests[-1]))
        self.wire.logits.assert_not_awaited()
        with self.assertRaisesRegex(ValueError,'No valid recovery'):
            await self.simulate('v3-program-g',[bad]+[SKIP]*5+[bad])
        self.assertEqual(len(self.requests),7)

    async def test_joint_is_tool_only_and_uses_ids(self):
        a=proposal('ocr',image='img_0')
        b=proposal('calculator',expression='1+2')
        action,review=await self.simulate('v3-joint-n',[a,ANSWER,b,SKIP,SKIP,SKIP],
                                         batches=[batch(item(2,3),item(0,1))])
        self.assertEqual(self.counts,dict(native_planner=6,joint_evidence=1,consistency=2,sufficiency=1))
        self.assertEqual(action['tool'],'calculator')
        self.assertEqual(self.pool['combined'],[-.1,1.9,2.9])
        self.assertEqual(review['evidence']['level'],3)
        query=next(m for stage,m in self.requests if stage=='joint_evidence')
        self.assertEqual([c['candidate_id'] for c in json.loads(query[1]['content'])['candidates']],['0','2'])
        self.assertNotIn('Plan for',str(query))
        self.assertNotIn('ReturnAnswer',str(query))

    async def test_joint_partial_retry_and_missing_axis(self):
        a=proposal('ocr',image='img_0')
        b=proposal('calculator',expression='1+2')
        await self.simulate('v3-joint-n',[a,b]+[SKIP]*4,
            batches=[batch(item(1,2),item(0,1),item(0,3)),batch(item(1,0))])
        requests=[json.loads(m[1]['content']) for stage,m in self.requests if stage=='joint_evidence']
        self.assertEqual(len(requests),2)
        self.assertEqual(requests[1]['candidates'],requests[0]['candidates'][:1])
        self.assertEqual(self.counts['consistency'],2)
        self.assertIsNone(self.pool['grades'][0]['evidence'])
        self.assertEqual(self.pool['grades'][1]['evidence']['level'],2)
        self.assertEqual(self.pool['combined'],[.65,1.4])

    async def test_joint_empty_single_and_truncation(self):
        await self.simulate('v3-joint-n',[ANSWER]+[SKIP]*5)
        self.assertEqual(self.counts['joint_evidence'],0)
        a=proposal('ocr',image='img_0')
        await self.simulate('v3-joint-n',[a]+[SKIP]*5+[ANSWER],scores={'consistency':-1},
            batches=[(batch(item(0,3))[0],'length'),batch(item(0,0))])
        self.assertEqual(self.counts,dict(native_planner=7,joint_evidence=2,consistency=1))
        self.assertEqual(self.pool['combined'],[-3])
        self.assertEqual(self.pool['recovery'],'all_applicable_negative')
        self.assertIn('Revise the next action',str(self.requests[-1]))

    async def test_joint_visual_content_and_independent_review(self):
        view=ReviewHistory(information=[dict(step=1,observation='Generated img_1',attachments=[1])],
                           images=[dict(type='image')],history=[dict(error='PRIVATE')])
        async def generate(m,*a,**kw):
            self.assertEqual(m[1]['content'][0],view.images[0])
            self.assertNotIn('PRIVATE',str(m))
            self.assertIn('Generated img_1',str(m))
            return batch(item(3,2))
        sel=Selector(Mock(generation=generate),'v3-joint-n',42,'q','Read?','AB','shots')
        result=await joint_n.review(sel,[(3,dict(tool='ToolGroup',args={'calls':[]}))],view,2,18,'normal')
        self.assertAlmostEqual(result[3]['score'],1/3)

    def test_control_strength_and_missing(self):
        for n,g,expected in [(-1,1,-1.5),(1,-1,1.5),(1,1,3),(-1,-1,-3)]:
            row=dict(evidence=dict(score=n),consistency=dict(score=g))
            self.assertEqual(adjustment('v3-joint-n',row),expected)
            self.assertEqual(adjustment('v3-lanes',row),n+g)
        self.assertEqual(adjustment('v3-joint-n',dict(sufficiency=dict(score=1))),2)
        missing=dict(evidence=None,consistency=dict(score=-1))
        self.assertIsNone(trigger([dict(tool='ocr')],[missing]))
        self.assertEqual(adjustment('v3-joint-n',missing),-.75)
        self.assertEqual(adjustment('v3-joint-n',dict(evidence=dict(score=1),consistency=None)),2.25)
