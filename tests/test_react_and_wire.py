from collections import defaultdict
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image

from image_mac import prompts, run
from image_mac.report import summarize
from image_mac.wire import Wire, stable_seed


def tool(i):
    return dict(id=str(i), type='function', function=dict(name='calculator', arguments='{"expression":"2+2"}'))


class Alignment(unittest.IsolatedAsyncioTestCase):
    async def replay(self, replies, paper=False, schema_last=False):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)
            bench='HR_Bench'
            sample=data/'data'/bench/'evaluation'/'dataset.jsonl'
            sample.parent.mkdir(parents=True)
            sample.write_text('{}')
            image=data/'images'/bench/'images'/'x.jpg'
            image.parent.mkdir(parents=True)
            Image.new('RGB',(128,128),'gray').save(image)
            row=dict(idx=1,question='Choose.',type='multi-choice',choices=['one','two'],answer='one',images=['x.jpg'])
            args=SimpleNamespace(data=data,bench=bench,mode='react',paper=paper,schema_last=schema_last,seed=42,client_parser=None,
                                 model='Qwen3.5-9B',url='http://localhost:8000/v1',out=data/'out',
                                 limit=None,local_tools=True,offline_tools=False)
            generator=AsyncMock(side_effect=replies)
            with patch.dict(os.environ,MUSE_SHARED_GPU='0'), patch.dict(run.SPLITS,{bench:1}), \
                 patch.object(run,'rows',return_value=[row]), patch.object(run,'metadata',return_value=defaultdict(dict)), \
                 patch.object(run,'verified',return_value=True), patch.object(run.Wire,'generation',generator), \
                 patch.object(run.ImageAgent,'_call_tool',return_value={'result':4}) as execute:
                await run.run(args)
            path=next(args.out.glob('*-1.json'))
            protocol=json.loads((args.out/'protocol.json').read_text())
            self.assertEqual(protocol['on_limit'],'fresh_with_notool_seed')
            self.assertEqual(protocol['on_length'],'failed_step_feedback')
            self.assertTrue(summarize(args.out)[5].endswith('/revised'))
            return json.loads(path.read_text()), generator.await_args_list, execute.call_count

    async def test_truncated_native_reply_is_discarded(self):
        partial=({'content':'unfinished','tool_calls':[tool(1)]},'length')
        row, calls, executed=await self.replay([partial,partial,({'content':'Answer: A'},'stop')])
        self.assertEqual(executed,0)
        self.assertEqual(row['termination'],'answer')
        self.assertEqual(row['action_rounds'],3)
        self.assertTrue(row['score'])
        self.assertEqual([c.args[2] for c in calls],[stable_seed(42,'HR_Bench:1',i,'react') for i in range(3)])
        self.assertEqual(calls[1].args[0][-1],{'role':'user','content':run.REACT_FAILURE})
        self.assertNotIn('unfinished',str(calls[1].args[0]))

    async def test_budget_fresh(self):
        row,calls,executed=await self.replay([({'tool_calls':[tool(i) for i in range(21)]},'tool_calls'),
                                              ({'content':'Answer: A'},'stop')])
        self.assertEqual(executed,20)
        self.assertEqual(row['termination'],'fresh')
        self.assertTrue(row['forced'] and row['score'])
        self.assertEqual(calls[-1].args,([dict(role='system',content=prompts.FRESH),calls[0].args[0][1]],
                                         .1,stable_seed(42,'HR_Bench:1','notool'),10000,'notool'))
        self.assertEqual(calls[-1].kwargs,{})

    async def test_limit_after_lengths_and_incomplete_fresh(self):
        row,calls,executed=await self.replay([({'content':'Answer: A'},'length')]*21)
        self.assertEqual((executed,len(calls)),(0,21))
        self.assertEqual(row['termination'],'Incomplete no-tool reply: length')
        self.assertTrue(row['forced'])

    async def test_independent_completions_are_sorted(self):
        w=Wire('http://localhost:8000/v1','test',Mock())
        self.addAsyncCleanup(w.http.aclose)
        w.post=AsyncMock(side_effect=[{'tokens':[2]},dict(choices=[
            dict(index=i,finish_reason='stop',message={'content':str(i)}) for i in [2,0,3,1]])])
        result=await w.generation([], .8, 42,10000,'native_planner',n=4)
        self.assertEqual(w.post.await_args.args[1]['n'],4)
        self.assertEqual([m['content'] for m,_ in result],list('0123'))

    async def test_partial_batch_does_not_count_as_four(self):
        w=Wire('http://localhost:8000/v1','test',Mock())
        self.addAsyncCleanup(w.http.aclose)
        w.post=AsyncMock(side_effect=[{'tokens':[2]},dict(choices=[{'index':i} for i in [0,1,1,3]])])
        with self.assertRaisesRegex(ValueError,'duplicate completion indices'):
            await w.generation([], .8, 42,10000,'native_planner',n=4)

    async def test_temperature_override_keeps_new_policy(self):
        row,calls,executed = await self.replay([
            ({'tool_calls':[tool(1)]},'length'),
            ({'tool_calls':[tool(i) for i in range(20)]},'tool_calls'),
            ({'content':'Answer: A'},'stop')], paper=True)
        self.assertEqual(executed,19)
        self.assertEqual(calls[1].args[0][-1]['content'],run.REACT_FAILURE)
        self.assertEqual(row['termination'],'fresh')
        self.assertEqual((calls[0].args[1],calls[-1].args[1]),(.7,.1))

    def test_ignore_archived_react(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            (path/'protocol.json').write_text(json.dumps({'mode':'react','profile':'aligned'}))
            self.assertIsNone(summarize(path))

    async def test_normal_submission(self):
        row,calls,executed=await self.replay([({'content':'Answer: B'},'stop')])
        self.assertEqual((len(calls),executed),(1,0))
        self.assertFalse(row['score'])
        self.assertFalse(row['forced'])
        self.assertEqual(row['termination'],'answer')

    async def test_single_json_history_and_submission(self):
        action = '{"tool":"calculator","args":{"expression":"2+2"}}'
        answer = '{"tool":"ReturnAnswer","args":{"answer":"A"}}'
        row,calls,n=await self.replay([
            ({'content':'I will check the sum.\n'+action},'stop'),
            ({'content':answer},'stop')],schema_last=True)
        self.assertEqual(n,1)
        self.assertTrue(row['score'])
        self.assertEqual(row['action_rounds'],2)
        history=calls[1].args[0]
        self.assertEqual(history[2],dict(role='assistant',content='I will check the sum.\n'+action))
        self.assertEqual(history[3]['content'],'Result: 4')
        self.assertIsNone(calls[1].kwargs['tools'])
        self.assertEqual(history[-1]['content'],run.react_json.OUTPUT)
        self.assertNotIn('Answer: [single capital letter]',str(history))

    async def test_single_json_rejects_mixed_actions(self):
        call = '{"tool":"calculator","args":{"expression":"2+2"}}'
        answer = '{"tool":"ReturnAnswer","args":{"answer":"A"}}'
        invalid = [call+'\n'+call, call+'\n'+answer,answer+'\n'+call,
                   '['+call+']',call+answer,answer+'\nmore text','Answer: A',
                   '{"tool":"ReturnAnswer","args":{"answer":"AB"}}',
                   '{"tool":"ReturnAnswer","args":{"answer":"Z"}}',
                   '{"tool":"calculator","args":{}}',
                   '{"tool":"calculator","args":{"expression":"2+2","tool":"ocr"}}',
                   '{"tool":"calculator","tool":"ReturnAnswer","args":{"answer":"A"}}']
        replies = [({'content':v},'stop') for v in invalid]
        replies.extend([({'tool_calls':[tool(1)]},'tool_calls'),
                        ({'content':call},'length'),({'content':answer},'stop')])
        row,calls,n=await self.replay(replies,schema_last=True)
        self.assertEqual(n,0)
        self.assertTrue(row['score'])
        self.assertEqual(row['action_rounds'],len(replies))
        self.assertEqual(calls[1].args[0][-2]['content'],run.react_json.INVALID)
        self.assertEqual(calls[-1].args[0][-2]['content'],run.REACT_FAILURE)
        self.assertEqual([c.args[2] for c in calls],
                         [stable_seed(42,'HR_Bench:1',i,'react') for i in range(len(replies))])

    async def test_single_json_fresh_preserves_notool_prompt(self):
        row,calls,n=await self.replay([({'content':'[]'},'stop')]*20+
                                        [({'content':'Answer: A'},'stop')],schema_last=True)
        self.assertEqual(n,0)
        self.assertTrue(row['score'] and row['forced'])
        self.assertIn('Answer: [single capital letter]',str(calls[-1].args[0]))
        self.assertNotIn('ReturnAnswer',str(calls[-1].args[0]))
        self.assertEqual(calls[-1].args[2],stable_seed(42,'HR_Bench:1','notool'))
