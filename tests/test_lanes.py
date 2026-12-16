import asyncio
import json
from types import SimpleNamespace
from pathlib import Path

import pytest
from spatial_agent.config import SpatialAgentConfig, set_config
from spatial_agent.mac import lanes, lanes_prompts as p, memory
from spatial_agent.mac.format import format_response
from spatial_agent.mac.storage import clean

A = dict(tool='ReturnAnswer',args={'answer':'A'})
B = dict(tool='ReturnAnswer',args={'answer':'B'})
SHOW = dict(tool='show',args={'image':'InputImages[0]'})
TIME = dict(tool='tools.Time.frame_to_seconds',args={'frame_index':10})
IMG = {'type':'image_url','image_url':{'url':'data:image/png;base64,NEVER_SAVE'}}
STOP = dict(finish_reason='stop',output_empty=False,output_truncated=False)
LENGTH = dict(finish_reason='length',output_empty=False,output_truncated=True)
ROOT = Path(__file__).resolve().parents[1]


def raw(call):
    return format_response(dict(purpose='Check',reasoning='PRIVATE_PLAN',next_goal='Decide',tool_call=call))


def grade(n):
    return dict(score=n,evaluation='The target is visible.',suggestion='Check the reference frame.')


def fixture(draws, ratings=None):
    cfg=SpatialAgentConfig()
    cfg.update_from_dataset_json(str(ROOT/'protocol/dataset.json'))
    cfg.update_from_model_json(str(ROOT/'protocol/model.json'))
    cfg.controller_mode="memory_controller"
    cfg.enable_planning=True
    cfg.tools_to_use=["Reconstruct","SAM3"]
    set_config(cfg)
    calls, events=[], []
    async def generate(messages,**params):
        purpose=params['purpose']
        calls.append((purpose,messages,params))
        if purpose.endswith('_evaluator'):
            assert 'PRIVATE_PLAN' not in str(messages)
            result=(ratings or {}).get(purpose,[0]).pop(0)
            if result=='length':return json.dumps(grade(1)),None,LENGTH
            return json.dumps(grade(result)),None,STOP
        item=draws.pop(0)
        return (raw(item) if isinstance(item,dict) else item),None,STOP
    state=dict(session_id='id',instruction='Question?\nA. one\nB. two',input_metadata={'is_video': True},
               step_count=0,max_steps=30,mac_history=[],selected_reviews=[])
    env=dict(agent_config=cfg,llm_client=SimpleNamespace(generate=generate),
             logger=SimpleNamespace(log_step=lambda _,e:events.append(e)))
    return state,dict(configurable=env),calls,events


def run(case):
    s,c,_,_=case
    return asyncio.run(lanes.choose(s,c,[dict(role='user',content=s['instruction'])]))


def test_lanes_selection(monkeypatch):
    case=fixture([SHOW,'NO_ALTERNATIVE',SHOW,TIME,A,B],
        dict(evidence_evaluator=[1,0],consistency_evaluator=[1,1],sufficiency_evaluator=[0,-1]))
    async def score(client,ctx,pool,session):
        assert len(pool)==4 and 'Alternative candidate' not in str(ctx)
        return [-1,-1,-.2,-.3],[]
    monkeypatch.setattr(lanes,'score',score)
    reply,review=run(case)
    _,_,calls,events=case
    assert reply==raw(SHOW) and review['grades']['evidence']==grade(1)
    assert [c[2]['role_params'].temperature for c in calls[:6]]==[0,1,1,1,1,1]
    assert len(set(c[2]['seed'] for c in calls))==12
    assert all(p.LANES[i] in calls[i+1][1][-1]['content'] for i in range(5))
    assert events[-1]['combined']==[1,0,-.2,-2.3]
    assert events[-1]['base_argmax']=='c3' and events[-1]['selected']=='c1'
    assert all(c[2]['response_format']==p.SCHEMA for c in calls[6:])


def test_incomplete_axis_and_single():
    case=fixture([SHOW]+['NO_ALTERNATIVE']*5,
                 dict(evidence_evaluator=['length','length'],consistency_evaluator=[-1]))
    _,review=run(case)
    assert review['grades']==dict(evidence=None,consistency=grade(-1))
    assert case[-1][-1]['aggregate']==[-1] and case[-1][-1]['base_logits'] is None
    assert len(case[2])==8
    assert lanes.value(dict(evidence=None,consistency=None)) is None


@pytest.mark.parametrize('first',[None,SHOW,A])
def test_repair(first):
    draws=([first]+['NO_ALTERNATIVE']*5 if first else ['bad']*6)+[B]
    case=fixture(draws,dict(evidence_evaluator=[-1],consistency_evaluator=[-1],sufficiency_evaluator=[-1]))
    assert run(case)==(raw(B),None)
    purpose,messages,params=case[2][-1]
    assert purpose=='lanes_recovery' and params['role_params'].temperature==.5
    assert ('"suggestion"' if first else '"invalid"') in messages[-1]['content']
    assert case[-1][-1]['rescored'] is False and 'PRIVATE_PLAN' not in str(messages)


def test_bad_repair():
    case=fixture(['bad']*7)
    with pytest.raises(lanes.InvalidRecovery):run(case)
    assert len(case[2])==7 and case[-1][-1]['selected'] is None


def test_views_and_history():
    s,c,_,_=fixture([])
    cfg=c['configurable']['agent_config']
    s['variable_registry']={'result_0':{'type':'float','value':123.456}}
    feedback='=== Step 0 Execution Feedback ===\n[SUCCESS] Tool call executed in 0.5s.\n[Output]\nPRIVATE_VALUE'
    obs=memory.observation({'stdout':'PRIVATE_VALUE'},feedback,1)
    hist=[dict(step=0,call=SHOW,status='success',feedback=feedback,attachments=[IMG],observation=obs),
          dict(step=1,call=TIME,status='error',observation=memory.observation({'error':'FAIL_DIAG'},'FAIL_DIAG'))]
    s['mac_history']=hist
    for axis in ('evidence','sufficiency'):
        req=p.messages(axis,s,cfg,dict(call=SHOW if axis=='evidence' else A,candidate_id='c1'),{})
        assert req[1]['content'][1:]==[IMG] and 'PRIVATE_VALUE' in str(req)
        assert 'FAIL_DIAG' not in str(req) and 'NEVER_SAVE' not in str(clean(req))
        assert req[0]['content'].count('Correct answer:')==0
    g=p.messages('consistency',s,cfg,dict(call=SHOW,candidate_id='c1'),{})[1]['content']
    assert json.loads(g[0]['text'])['prior_identical_steps']==[0] and 'FAIL_DIAG' in str(g)
    assert all(x not in str(g) for x in ('PRIVATE_VALUE','NEVER_SAVE','123.456'))
    msgs=[dict(role='assistant',content=raw(SHOW)),dict(role='user',content=[dict(type='text',text=feedback),IMG])]
    reviews=[dict(step=0,call=SHOW,grades={'evidence':grade(1)})]
    assert len(lanes.reviewed_context(msgs,hist,reviews))==3
    assert lanes.reviewed_context(msgs,hist+[dict(step=2)],reviews)==msgs
    assert lanes.reviewed_context(msgs[1:],hist,reviews)==msgs[1:]


@pytest.mark.parametrize('bad',[True,0.0,2,'1',None])
def test_review_schema(bad):
    with pytest.raises(ValueError):p.parse_grade(json.dumps(grade(bad)))


def test_numeric_and_seed():
    cfg=fixture([])[1]['configurable']['agent_config']
    a=lanes.seed_for(cfg,'item',0,1)
    cfg.decode_seed+=1
    assert a!=lanes.seed_for(cfg,'item',0,1)
    num=dict(tool='ReturnAnswer',args={'answer':0})
    assert lanes.parse(raw(num),STOP,0,'How many?')==num
    with pytest.raises(ValueError):lanes.parse(raw(num),STOP,0,'A. 1\nB. 2')


def test_native_json_cannot_hide_another_action():
    with pytest.raises(ValueError):
        lanes.parse(raw(SHOW)+'\n```json\n'+json.dumps(A)+'\n```',STOP,0,'Question?')


def test_anchor_only_at_zero():
    from spatial_agent.llm.client import LLMClient
    from openai.types.chat import ChatCompletion
    from dataclasses import replace
    cfg=fixture([])[1]['configurable']['agent_config']
    cfg.enable_logging=False
    cfg.enforce_context_budget=False
    cfg.context_output_policy="strict"
    client=LLMClient(cfg)
    seen=[]
    async def create(**kwargs):
        seen.append(kwargs)
        return ChatCompletion.model_validate(dict(id='fake',created=0,model='test',object='chat.completion',
            choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=raw(A)))]))
    client._get_client=lambda ep: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    async def run_client():
        kw=dict(messages=[dict(role='user',content='Question')],role_params=replace(cfg.main_params,temperature=0),
                usage_session_id='id',seed=43)
        await client.generate(**kw,purpose='lanes_anchor')
        with pytest.raises(ValueError):await client.generate(**kw,purpose='native')
        cfg.spatial_protocol='v2'
        with pytest.raises(ValueError):await client.generate(**kw,purpose='lanes_anchor')
    asyncio.run(run_client())
    assert len(seen)==1 and seen[0]['seed']==43 and seen[0]['temperature']==0
    assert seen[0]['extra_body']['chat_template_kwargs']['enable_thinking'] is False


@pytest.mark.parametrize('wrong_prefix',[False,True])
def test_teacher_forcing_shared_visual_prefix(monkeypatch,wrong_prefix):
    from spatial_agent.mac import scoring
    cfg=fixture([])[1]['configurable']['agent_config']
    cfg.enable_logging=False
    cfg.enforce_context_budget=False
    cfg.context_output_policy="strict"
    async def tokenize(client,path,payload):
        assert not payload['add_special_tokens']
        return {'tokens':[1,2 if 'show' in payload['prompt'] else 3]}
    async def create(**kwargs):
        assert kwargs['messages'][0]['content']==[IMG]
        assert kwargs['extra_body']['continue_final_message'] and kwargs['max_tokens']==1
        end=2 if 'show' in kwargs['messages'][-1]['content'] else 3
        prefix=99 if wrong_prefix and end==3 else 100
        body=dict(prompt_token_ids=[prefix,1,end],prompt_logprobs=[None,
            {'1':{'logprob':-1}},{str(end):{'logprob':-end}}])
        return SimpleNamespace(model_dump=lambda:body)
    monkeypatch.setattr(scoring,'post',tokenize)
    client=SimpleNamespace(config=cfg,_model='test',_pick_endpoint=lambda s:'local',
        _get_client=lambda ep:SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
        _record_usage=lambda *a:None)
    job=scoring.score(client,[dict(role='user',content=[IMG])],
                      [dict(candidate_id=str(i),call=a) for i,a in enumerate([SHOW,A])],'sample')
    if wrong_prefix:
        with pytest.raises(ValueError,match='contexts differ'):asyncio.run(job)
    else:
        z,details=asyncio.run(job)
        assert z==[-1.5,-2.0]
        assert details[0]['image_prefix_sha256']==details[1]['image_prefix_sha256']


def test_nonempty_mask_can_be_shown():
    import numpy as np
    from spatial_agent.kernel_types.per_frame_types import PerFrameMask
    masks = np.zeros((1, 1, 64, 96), dtype=bool)
    masks[0, 0, 20:40, 30:60] = True
    result = PerFrameMask(masks, ['object'], [1], [490]).visualize(frame=490)
    assert result.frame_index == 490 and result.image.size == (96, 64)
    assert np.asarray(result.image).std() > 0
