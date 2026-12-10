"""Render representative native requests from the currently checked-out source tree."""
import ast
import json
import re
import sys
from pathlib import Path
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT))
from spatial_agent.config import SpatialAgentConfig,set_config
from spatial_agent.kernel_types.metadata import Metadata
from spatial_agent.llm.planning_prompt import build_planning_system_prompt,build_planning_user_message
from spatial_agent.llm.react_prompt import build_react_system_prompt

def panel(title,value):
    if not isinstance(value,str):value=json.dumps(value,indent=2,ensure_ascii=False)
    return f'\n<details>\n<summary>{title}</summary>\n\n````text\n{value.strip()}\n````\n\n</details>\n'

def render(branch):
    cfg=SpatialAgentConfig(executor_type='react')
    cfg.update_from_dataset_json(str(ROOT/'protocol/dataset.json'))
    set_config(cfg)
    meta=Metadata(is_video=True,num_images=96,fps=25,total_frames=960,duration_sec=38.4)
    indices=list(range(0,96,3));absolute=[i*10 for i in indices]
    args=dict(key_frame_indices=absolute,key_frame_list_indices=indices)
    readme=(ROOT/'README.md').read_text()
    for name,full in [('01 · 开头规划 / system',build_planning_system_prompt(cfg,meta)),('02 · 开头规划 / user',build_planning_user_message('{question and options}',**args,num_total_images=96)),('03 · 主 Agent / system',build_react_system_prompt(meta.to_dict(),**args))]:
        start=readme.index('<details>\n<summary>'+name)
        end=readme.index('</details>',start)+len('</details>')
        readme=readme[:start]+panel(name,full).strip()+readme[end:]
    if '## 实际评审消息' in readme:
        readme=readme.split('## 实际评审消息',1)[0]+'## 逐阶段提示词'+readme.split('## 逐阶段提示词',1)[1]
    if '/mac-' in branch:
        state=dict(instruction='{question}\nA. {option A}\nB. {option B}',input_metadata=meta.to_dict(),step_count=2,max_steps=30,mac_history=[],variable_registry={})
        access=dict(key_frame_count=32,key_frame_list_indices=indices,original_frame_indices=absolute,reference_image_count=0)
        pool=[dict(candidate_id='c1',call=dict(tool='tools.Time.frame_to_seconds',args=dict(frame_index=25))),dict(candidate_id='c2',call=dict(tool='ReturnAnswer',args=dict(answer='A')))]
        extra=''
        from spatial_agent.mac import evaluators
        if branch.endswith('v2'):jobs=evaluators.requests(state,pool,cfg,access)
        elif branch.endswith('v3-ng'):
            from spatial_agent.mac.v3_evaluators import prepare
            jobs=prepare(state,pool,cfg,access)
        else:
            from spatial_agent.mac import ngs
            jobs={axis:dict(system=s,user=u) for axis,s,u in ngs.jobs(state,pool,cfg,access)}
            if branch.endswith('mac-v4'):
                from spatial_agent.mac.v4_reviews import FORMAT
                for rec in jobs.values():rec['system']+='\n'+FORMAT
        for axis,rec in jobs.items():
            if getattr(cfg,'mac_evaluator_candidates_last',False):
                u=rec['user'];u['candidates']=u.pop('candidates')
            extra+=panel(axis+' / system',rec['system'])+panel(axis+' / user',rec['user'])
        readme=readme.replace('## 逐阶段提示词','## 实际评审消息\n\n以下使用同一合成状态，由本分支请求构造器组装。题目和选项为占位符。\n'+extra+'\n## 逐阶段提示词')
    return readme
if __name__=='__main__':
    print(render(sys.argv[1]))
