import json
import math
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,Mock,patch

from image_mac import belief, bg, prompts, stop
from image_mac.controller import Selector
from image_mac.review_history import ReviewHistory
from scripts.preview_react import examples


TOOLS = examples()[0]
CTX = [dict(role='system',content='Tools'),dict(role='user',content=[dict(type='image')])]
CHECK = dict(check=True,evaluation='The sign is partly obscured.',gap='Read its last word.',tool='ocr')
ALLOW = dict(check=False,evaluation='The word is clear.',gap=None,tool=None)
TOOL = dict(tool='ocr',args=dict(image='img_0'))
SKIP = dict(content='NO_ALTERNATIVE')
OCR = dict(content='Read this.',tool_calls=[dict(function=dict(name='ocr',arguments=json.dumps(TOOL['args'])))])
OTHER = dict(content='Calculate.',tool_calls=[dict(function=dict(name='calculator',arguments='{"expression":"2+2"}'))])


class Distribution(unittest.IsolatedAsyncioTestCase):
    async def test_top_and_exact_for_missing(self):
        top = dict(token='token_id:10',logprob=-1.)
        row = dict(logprobs=dict(content=[dict(top_logprobs=[top])]))
        responses = [dict(tokens=[10]),dict(tokens=[20]),dict(prompt_token_ids=[1,2],choices=[row]),
            dict(prompt_token_ids=[1,2,20],prompt_logprobs=[None,None,{'20':dict(logprob=-2.)}])]
        wire=Mock(post=AsyncMock(side_effect=responses))
        ctx = CTX+[dict(role='user',content=prompts.REVIEW+' hidden')]
        q=await belief.read(wire,ctx,['A','B'])
        self.assertAlmostEqual(q['A'],1/(1+math.exp(-1)))
        self.assertAlmostEqual(sum(q.values()),1.)
        requests=wire.post.await_args_list
        self.assertNotIn('hidden',str(requests))
        self.assertEqual(requests[-1].args[1]['messages'][-1]['content'],'Answer: B')
        self.assertEqual(wire.emit.call_args.kwargs['teacher_forced'],['B'])
        responses[-1]['prompt_token_ids']=[1,3,20]
        with self.assertRaisesRegex(ValueError,'prefix'):
            await belief.read(Mock(post=AsyncMock(side_effect=responses)),ctx,'AB')

    def test_boundaries(self):
        for n in [2,3,4,5,8]:
            self.assertAlmostEqual(bg.uncertainty({i:1/n for i in range(n)}),1)
            for p in [.90,.99999,1.]:
                u=bg.uncertainty({i:p if i==0 else (1-p)/(n-1) for i in range(n)})
                for level in range(4):
                    self.assertEqual(bg.priority(level,u,0)>bg.THRESHOLD,level>=2)
        for n in range(2,9):
            for j in range(101):
                p=1/n+(1-1/n)*j/100
                q={i:p if i==0 else (1-p)/(n-1) for i in range(n)}
                u=bg.uncertainty(q)
                self.assertLessEqual(bg.priority(0,u,0),bg.THRESHOLD)
                self.assertGreater(bg.priority(2,u,0),bg.THRESHOLD)
                self.assertGreater(bg.priority(3,u,0),bg.THRESHOLD)
        self.assertEqual(bg.priority(3,0,1),0.)
        for level,u in [(1,.75),(2,.25),(3,.15)]:
            self.assertEqual(bg.priority(level,u,1),bg.THRESHOLD)
            self.assertGreater(bg.priority(level,u+.0001,1),bg.THRESHOLD)

    def test_documented_prompts(self):
        doc=(Path(__file__).resolve().parents[1]/'docs/belief-gated/README.md').read_text()
        for text in (bg.N,bg.S,belief.QUERY,bg.FIRST,bg.FORM,bg.ALTERNATIVE,
                     *bg.LANES,stop.FORCE,stop.OUTPUT):
            self.assertIn(text,doc)
        self.assertNotIn('Reference questions and correct answers',doc)
        self.assertNotIn('Answer: [single capital letter]',doc)

    def test_image_indices(self):
        view=ReviewHistory(images=[dict(type='image',id=3)],information=[dict(attachments=[1])])
        packed=bg.VisualState(view,[CTX[0],dict(role='user',content=[dict(type='image',id=i) for i in (1,2)])])
        parts=packed.evidence_content({})
        self.assertEqual([x['id'] for x in parts[:-1]],[1,2,3])
        state=json.loads(parts[-1]['text'])
        self.assertEqual(state['original_image_count'],2)
        self.assertEqual(state['information'],[dict(attachments=[3])])
        self.assertEqual(view.information,[dict(attachments=[1])])


class BG(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.stages=[]
        self.levels=[]
        self.gap=ALLOW
        self.tool=TOOL
        self.q={'A':.001,'B':.999}
        async def generate(m,temp,seed,budget,stage,**kw):
            self.stages.append(stage)
            if stage=='native_planner':
                self.assertNotIn('Answer:',m[-1]['content'])
                return next(self.proposals),'stop'
            if stage in ['answer_gap','joint_evidence']:
                self.assertEqual(m[1]['content'][0],CTX[1]['content'][0])
                state=json.loads(m[1]['content'][-1]['text'])
                self.assertEqual(state['original_image_count'],1)
                self.assertNotIn('reference examples',str(m))
            if stage=='joint_evidence':
                self.assertNotIn('ReturnAnswer',str(m))
                self.assertEqual(m[0]['content'],bg.N)
                data=dict(reviews=[dict(candidate_id=str(i),level=level,evaluation='Read a missing word.',
                          suggestion='Check its letters.') for i,level in enumerate(self.levels)])
            elif stage=='answer_gap':
                self.assertEqual(state['candidates'][0]['call']['args']['answer'],'B')
                data=self.gap
            elif stage=='gap_tool':
                data=self.tool
            else:
                self.fail(stage)
            return dict(content=json.dumps(data)),'stop'
        self.wire=Mock(generation=generate,logits=AsyncMock(return_value=[-.3,-.1]))
        self.sel=Selector(self.wire,'bg-mac',42,'test','Sign?','AB','reference examples')

    async def run_pool(self,items,step=0):
        self.proposals=iter(items+[SKIP]*(6-len(items)))
        with patch.object(belief,'read',new=AsyncMock(return_value=self.q)):
            return await self.sel.choose([],CTX,TOOLS,step,20-step)

    async def test_high_confidence_intermediate_still_runs(self):
        self.levels=[2]
        action,grades=await self.run_pool([dict(content='Answer: A'),OCR])
        self.assertEqual(action,TOOL)
        self.assertEqual(grades['evidence']['level'],2)
        self.assertNotIn('score',grades['evidence'])
        self.assertEqual(self.stages,['native_planner']*6+['joint_evidence'])

    async def test_no_tool_checks_even_at_high_confidence_and_never_rescores(self):
        self.gap=CHECK
        self.assertEqual(await self.run_pool([]),(TOOL,None))
        self.assertEqual(self.stages,['native_planner']*6+['answer_gap','gap_tool'])
        self.q={'A':.49,'B':.51}
        action,_=await self.run_pool([],1)
        self.assertEqual(action['args']['answer'],'B')
        self.assertEqual(self.stages.count('answer_gap'),1)
        self.assertEqual(self.stages.count('gap_tool'),1)
        self.wire.logits.assert_not_awaited()

    async def test_bad_tool_rejected(self):
        self.gap=CHECK
        self.tool=dict(tool='ocr',args=dict(image='img_7'))
        self.assertEqual((await self.run_pool([]))[0]['args']['answer'],'B')
        self.assertEqual(self.stages.count('gap_tool'),1)

    async def test_n_missing_and_no_forced_submission_from_n(self):
        a,_=await self.run_pool([OCR],1)
        self.assertEqual(a['args']['answer'],'B')
        self.assertEqual(self.stages[-3:],['joint_evidence','joint_evidence','answer_gap'])

    async def test_tool_prior_used_only_for_eligible(self):
        self.levels=[3,2]
        action,_=await self.run_pool([OCR,OTHER])
        self.assertEqual(action,TOOL)
        self.assertEqual(len(self.wire.logits.await_args.args[1]),2)
        self.levels=[0,2]
        action,_=await self.run_pool([OCR,OTHER])
        self.assertEqual(action['tool'],'calculator')
        self.assertEqual(self.wire.logits.await_count,1)

    async def test_do_not_force_when_only_weak_checks(self):
        self.levels=[1]
        action,_=await self.run_pool([OCR])
        self.assertEqual(action['args']['answer'],'B')
        self.assertEqual(self.stages[-1],'answer_gap')
        self.assertFalse(self.sel.checked_gap)

    async def test_reserve_submission(self):
        a,_=await self.run_pool([],19)
        self.assertEqual(a['args']['answer'],'B')
        self.assertFalse(self.stages)
        action,_=await self.run_pool([dict(content='',tool_calls=OCR['tool_calls']+OTHER['tool_calls'])],18)
        self.assertEqual(action['args']['answer'],'B')
        self.assertFalse('joint_evidence' in self.stages)
