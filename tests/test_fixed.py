import json
import unittest
from unittest.mock import Mock, AsyncMock

from image_mac import fixed
from image_mac.controller import Selector, MAC_MODES
from image_mac.ordered import lane_request
from image_mac.run import OFFLINE
from image_mac.wire import stable_seed

TOOLS = [dict(function=dict(name=name,parameters={'type':'object'})) for name in OFFLINE]
SKIP = ({'content':'NO_ALTERNATIVE'},'stop')
ANSWER = ({'content':'Answer: B'},'stop')


def tool(*names, text='Check the image.'):
    return dict(content=text, tool_calls=[
        dict(function=dict(name=name,arguments=json.dumps({'image':'img_0'}))) for name in names]),'tool_calls'


class Fixed(unittest.IsolatedAsyncioTestCase):
    def test_prompt_boundaries(self):
        self.assertEqual(MAC_MODES, ('v3-lanes','v3-fixed'))
        self.assertCountEqual([name for f in fixed.FAMILIES.values() for name in f.tools],OFFLINE)
        for i in range(6):
            text=lane_request(1,i,[],fixed_directions=True)
            self.assertEqual('Answer: [single capital letter]' in text, i in (0,3))
            self.assertEqual('NO_ALTERNATIVE' in text, i!=0)
            self.assertEqual('Assigned family:' in text, i in fixed.FAMILIES)
            if i in fixed.FAMILIES:
                self.assertIn(fixed.FAMILIES[i].prompt,text)
            if i==3:
                self.assertIn(fixed.FREE,text)
        self.assertEqual(lane_request(1,0,[]),lane_request(1,0,[],fixed_directions=True))
        self.assertEqual(lane_request(1,6,[],{}),lane_request(1,6,[],{},fixed_directions=True))

    async def simulate(self,replies,negative=False):
        wire = Mock()
        wire.generation=AsyncMock(side_effect=replies)
        wire.logits=AsyncMock(side_effect=lambda ctx,calls:[-.5]*len(calls))
        sel=Selector(wire,'v3-fixed',42,'q','Question?','AB','shots')
        async def grade(action,*args):
            axes=['sufficiency'] if action['tool']=='ReturnAnswer' else ['evidence','consistency']
            return {k:dict(score=-1 if negative else 1) for k in axes}
        sel.grade=AsyncMock(side_effect=grade)
        result=await sel.choose([],[],TOOLS,0,20)
        pool=next(c.kwargs for c in wire.emit.call_args_list if c.args==('pool',))
        requests=wire.generation.await_args_list
        self.assertEqual(sel.grade.await_count,len(pool['calls']))
        self.assertNotIn('Assigned family:',str(wire.logits.await_args))
        self.assertNotIn('Assigned family:',str(sel.grade.await_args_list))
        return result,pool,requests

    async def test_reject_answer_mixed_group_and_wrong_family(self):
        result,pool,requests=await self.simulate([ANSWER,ANSWER,tool('crop','ocr'),SKIP,
                                                tool('crop'),tool('get_image2texts_similarity')])
        self.assertEqual([a['tool'] for a in pool['calls']],['ReturnAnswer','get_image2texts_similarity'])
        self.assertEqual(len(pool['checks']),4)
        self.assertEqual([c.args[1] for c in requests],[0.,1.,1.,1.,1.,1.])
        self.assertEqual(result[0],pool['calls'][0])

    async def test_skip_covered_families_keeps_seeds(self):
        # A free group covers two later slots. No generated crop or replacement request.
        result,pool,requests=await self.simulate([tool('localize_objects','crop'),ANSWER,tool('ocr','calculator'),SKIP])
        self.assertEqual([c.args[2] for c in requests],[stable_seed(42,'q',0,'proposal',i) for i in (0,3,4,5)])
        self.assertEqual([a['tool'] for a in pool['calls']],['ToolGroup','ReturnAnswer','ToolGroup'])
        self.assertEqual(len(pool['grades'][2]),2)

    async def test_early_stop_and_no_forced_answer(self):
        _,pool,requests=await self.simulate([tool('ocr'),tool('localize_objects'),tool('crop'),tool('zoom_in')])
        self.assertEqual((len(requests),len(pool['calls'])),(4,4))
        self.assertNotIn('ReturnAnswer',[a['tool'] for a in pool['calls']])

    async def test_recovery_is_free_and_not_rescored(self):
        for bad in (False,True):
            result,pool,requests=await self.simulate(
                [ANSWER if bad else SKIP,SKIP,SKIP,SKIP,SKIP,SKIP,ANSWER],bad)
            self.assertEqual(pool['recovery'],'all_applicable_negative' if bad else 'no_legal_candidates')
            self.assertEqual(result[0]['tool'],'ReturnAnswer')
            self.assertIsNone(result[1])
            self.assertEqual(requests[-1].args[1],.5)
            self.assertIn('## Revise the next action',requests[-1].args[0][-1]['content'])
            self.assertNotIn('Assigned family:',requests[-1].args[0][-1]['content'])
