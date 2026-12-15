"""Real native planner + LangGraph + Jupyter with synthetic replies and no GPU."""
import asyncio
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from test_lanes import fixture, raw, grade, SHOW, TIME, A, STOP, LENGTH


@pytest.mark.skipif(os.environ.get('SPATIAL_TEST_KERNEL')!='1', reason='Opt-in real Jupyter process')
@pytest.mark.parametrize('action',[SHOW,TIME,dict(tool='vlm.ask_with_thinking',
                                                args=dict(visual_input='InputImages[0]',question='What is shown?'))])
def test_kernel(action,monkeypatch,tmp_path):
    from spatial_agent.workflow import SpatialAgentWorkflow
    from spatial_agent.tools import ToolsModule
    from spatial_agent.mac.storage import iter_events
    monkeypatch.setattr(ToolsModule, 'TOOL_NAMES', ('Graph','Time','Mask','Geometry','Draw'))
    requests=[]
    monkeypatch.setenv("PYTHONPATH",str(Path(__file__).parent)+os.pathsep+os.environ.get("PYTHONPATH",""))
    class Synthetic:
        async def generate(self,messages,**kwargs):
            purpose=kwargs['purpose']
            requests.append((purpose,messages))
            if purpose=='planning':
                text='Check the target first.'
            elif purpose.endswith('_evaluator'):
                text=json.dumps(grade(1))
            else:
                observed=any('Execution Feedback ===' in str(m['content']) for m in messages)
                text=raw(A if observed else action)
            return text,None,STOP
        async def generate_vision_query(self,**kwargs):
            return 'synthetic truncated response',LENGTH
        def pop_session_usage(self,*args):return {}
        async def close(self):pass
    async def check():
        cfg=fixture([])[1]['configurable']['agent_config']
        cfg.llm_base_url='http://127.0.0.1:1/v1'
        cfg.llm_model='synthetic-no-api'
        cfg.tools_to_use=[]
        cfg.work_dir=str(tmp_path)
        cfg.max_steps=4
        cfg.num_key_frames=1
        cfg.mac_candidate_count=1
        cfg.mac_max_samples=1
        workflow=SpatialAgentWorkflow(cfg)
        await workflow.llm_client.close()
        workflow.llm_client=Synthetic()
        workflow.llm_client.config=cfg
        try:
            result=await workflow.arun(instruction='Which choice?\nA. one\nB. two',
                images=[Image.new('RGB',(32,32),'red')],frame_indices=[10],fps=25,
                total_video_frames=100,duration_sec=4,session_id='smoke')
            assert result['termination_reason']=='completed' and result['step_count']==2
            assert requests[0][0]=='planning' and 'image_url' not in str(requests[0][1])
            proposals=[m for k,m in requests if k=='lanes_anchor']
            assert 'Response Format (MANDATORY)' not in proposals[0][0]['content']
            assert 'Response Format (MANDATORY)' in proposals[0][-1]['content']
            assert 'Pre-execution review' in proposals[1][-2]['content']
            reviews=dict(requests)
            assert 'image_url' not in str(reviews['consistency_evaluator'])
            answer=reviews['sufficiency_evaluator']
            assert 'PRIVATE_PLAN' not in str(answer)
            content=answer[-1]['content']
            record=json.loads(content[0]['text'])['information'][0]
            assert record['call']==action
            if action==SHOW:
                assert record['attachments']==[1] and len(content)==2
                assert content[1]==proposals[1][-3]['content'][-1]
            elif action==TIME:
                assert 'value=0.4' in record['feedback']
            else:
                assert 'finish_reason=length' in record['feedback'] and 'output truncated' in record['feedback']
            events=list(iter_events(tmp_path/'session-smoke/trace.jsonl.gz'))
            assert sum(e['event_type']=='mac_decision' for e in events)==2
            assert 'base64,' not in json.dumps(events)
        finally:
            await workflow._kernel_pool.shutdown_all()
    asyncio.run(check())
