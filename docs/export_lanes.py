"""Render text-only audit copies of native, ordered model requests. No model calls."""
import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from spatial_agent.config import SpatialAgentConfig,set_config
from spatial_agent.kernel.feedback_collector import FeedbackCollector
from spatial_agent.kernel_types.input_images import InputImages
from spatial_agent.kernel_types.metadata import Metadata
from spatial_agent.kernel_types.vlm_module import _LOCATE_VERIFY_PREAMBLE
from spatial_agent.llm.frame_mapping import select_key_frame_indices,query_image_label
from spatial_agent.llm.react_prompt import build_react_system_prompt
from spatial_agent.llm.vision_prompt import get_locate_system_prompt,get_thinking_system_prompt
from spatial_agent.mac import fixed, lanes,lanes_prompts as p
from spatial_agent.mac.format import format_response
from spatial_agent.mac.memory import observation
from spatial_agent.mac.scoring import SCORING_PROMPT
from spatial_agent.nodes.llm_step_node import _state_messages_to_openai
from spatial_agent.nodes.plan_node import plan_node
from spatial_agent.nodes.router import COT_FALLBACK_SYSTEM_PROMPT

ROOT=Path(__file__).resolve().parents[1]
IMAGE=dict(type='image_url')
question='<question>\n\n<benchmark answer instruction>\nA. <option A>\nB. <option B>'
sections=[]


def render(title,messages,description='',schema=None):
    lines=[]
    for msg in messages:
        body=msg['content']
        if isinstance(body,list):
            body='\n'.join(x['text'] if x['type']=='text' else '<image>' for x in body)
        lines.append('['+msg['role']+']\n'+body)
    if schema:
        lines.append('[response_format]\n'+json.dumps(schema,indent=2))
    sections.append((title,description,'\n\n'.join(lines)))


def user(text):
    return dict(role='user',content=text)


class Mock:
    is_running=True
    _init_code='ready'
    async def reset_namespace(self):pass
    def set_injection_code(self,code):pass
    async def execute(self,*args,**kwargs):return SimpleNamespace(error=None)
    async def get_variables(self):return {}
    async def generate(self,messages,**kwargs):
        render('开头规划器',messages,'只收到题目、选项、工具说明及帧元数据。下游收到计划正文。')
        return '<initial plan and CHECKLIST>',None


async def export():
    cfg=SpatialAgentConfig()
    cfg.update_from_dataset_json(str(ROOT/'protocol/dataset.json'))
    cfg.update_from_model_json(str(ROOT/'protocol/model.json'))
    set_config(cfg)
    meta=Metadata(is_video=True,num_images=96,total_frames=960,fps=25,duration_sec=38.4,
                  reconstruct_max_frames=cfg.reconstruct_max_frames)
    pos=select_key_frame_indices(96,32)
    ids=[i*10 for i in pos]
    frames=[Image.new('RGB',(4,4)) for i in range(96)]
    inputs=InputImages(frames,[10*i for i in range(96)])
    mappings=dict(key_frame_indices=ids,key_frame_list_indices=pos,key_frame_video_idx=[0]*32)
    system=build_react_system_prompt(metadata=meta.to_dict(),**mappings)
    env=dict(kernel_manager=Mock(),tools_module=None,feedback_module=None,vlm_module=None,logger=None,
             system_prompt=system,input_images=inputs,metadata_obj=meta,llm_client=Mock(),
             key_frames=[frames[i] for i in pos],agent_config=cfg,**mappings)
    state=dict(session_id='doc',instruction=question,step_count=0,max_steps=cfg.max_steps,
               input_metadata=meta.to_dict())
    config={'configurable':env}
    module=importlib.import_module('spatial_agent.nodes.init_node')
    with patch.object(module,'_build_injection_code',return_value=''):
        initial=await module.init_node(state,config)
    plan=await plan_node(state,config)
    start=_state_messages_to_openai(initial['messages']+plan['messages'])
    render('主 Agent · 第一轮首项',start+[user(fixed.proposal(0,0,[]))],'T=0。顺序与实际 API 的 messages 一致。')
    show=dict(tool='show',args={'image':'InputImages[49]'})
    time=dict(tool='tools.Time.frame_to_seconds',args={'frame_index':490})
    ask=dict(tool='vlm.ask_with_thinking',args=dict(visual_input='InputImages[49]',question='<visual question>'))
    answer=dict(tool='ReturnAnswer',args={'answer':'B'})
    history=[]
    reviews=[]
    context=start.copy()
    for i,call in enumerate((show,time)):
        variables={} if not i else {'result_1':'result_1: float, value=19.6'}
        step=dict(step_index=i,execution_time_sec=0.12,show_images=[] if i else [{'images':[None]}],
                  new_variables=variables)
        feedback=FeedbackCollector.build_feedback(step,variables,[],structured_tool_call=True)
        if not i:
            feedback+='\n[show() budget] 31/32 images remaining.'
        history.append(dict(step=i,call=call,status='success',feedback=feedback,
                            observation=observation(step,feedback,int(not i)),attachments=[] if i else [IMAGE]))
        reviews.append(dict(step=i,call=call,grades={
            name:dict(score=1,evaluation='<evaluation>.',suggestion='<suggestion>.')
            for name in ('evidence','consistency')}))
        context.extend([dict(role='assistant',content=format_response(dict(purpose='<purpose>',
                       reasoning='<brief justification>',next_goal='<next goal>',tool_call=call))),
                        user(feedback if i else [dict(type='text',text=feedback),IMAGE])])
    context=lanes.reviewed_context(context,history,reviews)
    assert sum(p.REVIEW in str(m) for m in context)==2
    state.update(step_count=2,mac_history=history,variable_registry={'result_1':{'type':'float'}})
    access=dict(key_frame_count=32,reference_image_count=0,**mappings)
    render('主 Agent · 带最近两轮真实反馈的下一轮首项',context+[user(fixed.proposal(2,0,[]))],
           'T=0。此处用合成的两次已选动作展示消息位置，评分值和反馈仅为排版示例。')
    for attempt in range(1,6):
        render(f'主 Agent · 补采 {attempt}',context+[user(fixed.proposal(2,attempt,[time if attempt==5 else ask]))],
               'T=1。此例此前仅有一个有效提案，其他尝试可因重复、格式错误或放弃而未入池。')
    for call,label in ((ask,'工具'),(answer,'终答')):
        render('基础分 · '+label,context+[user(SCORING_PROMPT),dict(role='assistant',
               content=json.dumps(call,sort_keys=True,ensure_ascii=True,separators=(',',':')))],
               '最后一条 assistant 是候选动作后缀。两次请求的前缀相同。')
    for axis,title,call in [('evidence','N · 工具的预期证据增益',ask),
                            ('consistency','G · 工具可执行性及完全重复',ask),
                            ('sufficiency','S · 终答证据充分性',answer)]:
        render(title,p.messages(axis,state,cfg,dict(candidate_id='c1',call=call),access),
               '每个请求只评一个候选。下方 response_format 是传给服务的结构约束。',p.SCHEMA)
    for bench in ('cvbench','videomme'):
        cfg.benchmark=bench
        render('S · '+bench+' 问答示例版',p.messages('sufficiency',state,cfg,
            dict(candidate_id='c1',call=answer),access),'沿用同一个简化输入展示该基准的完整评分文字。',p.SCHEMA)
    cfg.benchmark='vsibench_unbiased'
    for reason in ('all_applicable_negative','no_legal_candidates'):
        invalid=reason=='no_legal_candidates'
        packet=dict(trigger=reason,candidates=[] if invalid else [dict(candidate_id='c1',call=answer)],
                    grades={} if invalid else {'c1':{'sufficiency':dict(score=-1,
                        evaluation='<evaluation>.',suggestion='<suggestion>.')}},
                    validation=[dict(sample=0,status='invalid',error='<validation error>') if invalid
                                else dict(sample=0,status='valid',candidate_id='c1')]+[
                                   dict(sample=i,status='abstained') for i in range(1,6)])
        render('恢复重提 · '+('空池' if invalid else '全负分'),context+[user(fixed.proposal(2,6,[],packet))],
               'T=0.5。R 只做原接口校验，有效时直接使用。')
    for title,method,q in [('vlm.locate',get_locate_system_prompt,_LOCATE_VERIFY_PREAMBLE+'<question argument>'),
                            ('vlm.ask_with_thinking',get_thinking_system_prompt,'<question argument>')]:
        render('隔离视觉工具 · '+title,[dict(role='system',content=method()),
               user([dict(type='text',text=query_image_label(inputs[49],1)),IMAGE,dict(type='text',text=q)])])
    render('预算耗尽 · Fresh no-tool',[dict(role='system',content=COT_FALLBACK_SYSTEM_PROMPT),
           user([IMAGE]*32+[dict(type='text',text=question+'\n\nThink step-by-step, then place your final answer inside \\boxed{}.')])])
    for mod in ['Time','Mask','Geometry','Reconstruct','SAM3','Graph','Draw']:
        docs=p.evaluators.tool_docs([dict(tool='tools.'+mod+'.method')],cfg,state['input_metadata'])
        render('G 动态工具契约 · '+mod,[dict(role='system fragment',content=docs.removeprefix(p.evaluators.CONTRACT))],
               '仅展示按候选工具追加的部分。引用 result_N 时还会带上 SAM3 和 Reconstruct 的返回对象说明。')
    return sections


def main():
    entries=asyncio.run(export())
    introduction=(ROOT/'docs/lanes_intro.md').read_text()
    blocks=[]
    for i,(name,note,body) in enumerate(entries,1):
        blocks.append(f'<details>\n<summary>{i:02} · {name}</summary>\n\n{note}\n\n````text\n{body.rstrip()}\n````\n\n</details>')
    (ROOT/'README.md').write_text(introduction.strip()+'\n\n'+'\n\n'.join(blocks)+'\n')


if __name__=='__main__':
    main()
