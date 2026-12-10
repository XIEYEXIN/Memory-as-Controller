"""Independent evidence-gain and execution-consistency evaluators."""
import json
from spatial_agent.mac.memory import views, metadata_view


EVIDENCE_PROMPT = '''你是独立的证据增益评估器，只判断候选工具调用能否新增有助于当前问题的证据。
information 仅含已成功执行的调用及有效反馈。planner_content 是执行前的目的和计划，
不是观察事实，不能覆盖工具反馈；候选尚未执行，不能把承诺的结果当成事实。
不要判断参数是否合法或与历史是否冲突，那是另一个评估器的职责。
主Agent还能直接看到初始关键帧及show图片，你只看到文字与访问范围；不能仅因工具文字
历史为空就断言Agent没有视觉证据。若充分性取决于你未看到的图片，应给0而不是据此给-1。

每个候选独立给整数分，允许同分：
+1：补充明确缺失且相关的观察、必要的中间结果，或有价值的细化、复核、冲突消解。
 0：新增价值确实不清楚，理由必须指出具体不确定在哪里。
-1：同一目标已有充分信息，明显重复、无关，或不产生实质信息。

不要求一个调用独立解决整题。已知变化前而缺变化后，获取后者可得+1。
同帧同问题已有明确回答，再问是-1；改问尚未知且相关的属性可得+1。
取得/显示图像、mask或3D重建不等于已经理解其语义；准备必要输入也可有增益。
坐标、距离、方向等问题应区分2D像素、归一化坐标、相机坐标与世界/3D坐标；
按实际调用目标判断能补什么，不把任意几何结果都当作所需证据。
稀疏采样未见目标不等于全片不存在；重复观察不能当作独立来源多数投票。
工具返回success不代表每个子结果完整可靠；空、报错、截断反馈不能补成完整证据。
信息不足时有针对性的复核可得+1，但为了更多调用或更多帧本身不加分。

ReturnAnswer 的作用是结束：关键证据足够作答给+1；是否足够不明确给0；
关键证据仍缺失或未实际提交答案给-1。支持数值、文字及选项答案，不能强制都选字母。
不排序、不改调用、不调用工具、不预知结果。
只返回JSON：{"evaluations":[{"candidate_id":"c1","reason":"一句具体理由","score":1}]}。
每个输入candidate_id恰好出现一次；每项仅含candidate_id、reason、score。'''


CONSISTENCY_PROMPT = '''你是独立的历史一致性评估器，只判断候选工具调用是否有明确执行错误或与实际历史冲突。
history 仅含执行过的调用字段和系统/工具反馈，没有主模型的reasoning；候选尚未执行。
不要判断证据增益或是否足够解题；重复但合法的调用应得+1。

每个候选独立给整数分，允许同分：
-1：存在明确参数/执行错误，使用不存在的变量或输入，违反工具契约，或与可靠历史明确矛盾。
+1：参数和前置条件成立，且没有已知事实证明错误或冲突。
 0：某个必要执行条件确实未知，理由须点明；不能把明确错误给0。

按上述顺序判断。未来观察尚未获得不属于执行条件未知。
InputImages[i] 的 i 是采样帧列表下标；frame_index 是原视频帧号，秒数需按fps换算。
结合metadata和工具契约核对输入、下标、区间、单位、结果类型及变量来源。
只能引用真实存在的result_N，不能引用本轮未执行的其它候选结果或失败后被回滚的变量。
一个调用的参数可含受限Python引用/切片以及原接口允许的单层结果方法调用；这不等于任意代码。
不是所有结果都有同名属性；2D mask、3D重建、帧列表和普通数值的契约要分别核对。
工具请求新观察本身不矛盾；重新检查可能有误的VLM回答也不构成冲突。
success不等于全部子结果成功；要读实际空值、错误、警告、截断与回滚信息。
生成finish_reason=length须结合实际调用是否完整判断，不能仅凭长度状态判执行不合法。

ReturnAnswer：提交形式符合当前题型且有明确一致支持给+1；有效答案但支持未知给0；
没有实际答案、题型/选项格式无效或与可靠反馈明确矛盾给-1。数值题和文字题不要求选项字母。
不以重复、无增益、不能独立解题作为扣分理由。不排序、不改调用、不调用工具。
只返回JSON：{"evaluations":[{"candidate_id":"c1","reason":"一句具体理由","score":1}]}。
每个输入candidate_id恰好出现一次；每项仅含candidate_id、reason、score。'''


CONTRACT = '''工具接口沿用SpatialClaw StructuredToolCall。候选为一个{"tool":name,"args":{...}}。
工具模块为tools.Reconstruct、tools.SAM3、tools.Time、tools.Mask、tools.Geometry、tools.Graph、tools.Draw，
以及vlm.locate、vlm.ask_with_thinking、show、ReturnAnswer；具体方法见相关原生说明。
它会被翻译成Python并在持久内核执行；普通结果存入result_<step>，show仅显示图片，ReturnAnswer提交答案。
参数字符串中的InputImages/result_N/Metadata等是受限Python引用；普通问题文本是字面字符串。
show的图片参数名可用image、images或visual_input，支持原接口接受的单图及图像列表。
metadata中的num_images是已采样帧数量，total_frames是原视频帧数，两者不可互换。
评估输入是文本视图，图片内容不在其中；显示过图片不代表评估器已看到其内容。
下列是原接口相关工具的说明，不是要求评估器执行Python：
'''


def tool_docs(calls, config, metadata):
    from spatial_agent.tools.reconstruct_tool import ReconstructTool
    from spatial_agent.tools.sam3_tool import SAM3Tool, SAM3_VIDEO_METHODS_PROMPT
    from spatial_agent.tools.time_utils import TimeUtils
    from spatial_agent.tools.mask_utils import MaskUtils
    from spatial_agent.tools.geometry_utils import GeometryUtils
    from spatial_agent.tools.graph_drawer import GraphDrawer
    from spatial_agent.tools.draw_utils import DrawUtils
    from spatial_agent.llm.react_sections import vlm_api_section, return_answer_section
    modules = dict(Reconstruct=ReconstructTool, SAM3=SAM3Tool, Time=TimeUtils,
                   Mask=MaskUtils, Geometry=GeometryUtils, Graph=GraphDrawer, Draw=DrawUtils)
    names = {c.get('tool', '').split('.')[1] for c in calls if c and c.get('tool', '').startswith('tools.')}
    # Result methods in argument expressions may need a result-type contract.
    serialized = json.dumps(calls)
    if 'result_' in serialized:
        names.update({'SAM3', 'Reconstruct'})
    parts = []
    for name in sorted(names):
        if name in modules:
            raw = modules[name].get_prompt_description(ablations=config.prompt_section_ablations)
            parts.append(raw.format(reconstruct_max_frames=config.reconstruct_max_frames,
                sam3_max_video_frames=config.sam3_max_video_frames, verify_visual='',
                sam3_video_methods=SAM3_VIDEO_METHODS_PROMPT.format(sam3_max_video_frames=config.sam3_max_video_frames)
                    if metadata.get('is_video') else ''))
    if any((c or {}).get('tool', '').startswith('vlm.') for c in calls):
        parts.append(vlm_api_section())
    if any((c or {}).get('tool')=='ReturnAnswer' for c in calls):
        parts.append(return_answer_section())
    from spatial_agent.llm.react_sections import tool_docs as structured_tool_docs
    return CONTRACT+structured_tool_docs('\n'.join(parts))


def requests(state, candidates, config, visual_access=None):
    information, history = views(state.get('mac_history', []))
    common = dict(question=state['instruction'], candidates=[
        dict(candidate_id=c['candidate_id'], call=c['call']) for c in candidates],
        metadata=metadata_view(state['input_metadata']))
    if visual_access is not None:
        common['initial_visual_access'] = visual_access
    actual = [r['call'] for r in history]
    candidate_calls = [c['call'] for c in candidates]
    # Each evaluator sees only the tool contracts needed by its own view.
    return dict(
        evidence=dict(system=EVIDENCE_PROMPT+'\n\n'+tool_docs(candidate_calls+[r['call'] for r in information], config, state['input_metadata']),
                      user={**common, 'information': information}),
        consistency=dict(system=CONSISTENCY_PROMPT+'\n\n'+tool_docs(candidate_calls+actual, config, state['input_metadata']),
                         user={**common, 'history': history,
                               'available_variables': sorted(state.get('variable_registry', {}))}))


def schema(ids):
    return {'type': 'json_schema', 'json_schema': {'name': 'candidate_scores', 'strict': True,
        'schema': {'type': 'object', 'properties': {'evaluations': {'type': 'array',
        'minItems': len(ids), 'maxItems': len(ids), 'items': {'type': 'object',
        'properties': {'candidate_id': {'type': 'string', 'enum': ids},
                       'reason': {'type': 'string'}, 'score': {'type': 'integer', 'enum': [-1, 0, 1]}},
        'required': ['candidate_id', 'reason', 'score'], 'additionalProperties': False}}},
        'required': ['evaluations'], 'additionalProperties': False}}}


def parse_scores(content, ids):
    value = json.loads(content)
    if not isinstance(value, dict) or set(value) != {'evaluations'}:
        raise ValueError('Wrong evaluator envelope')
    scores = {}
    for row in value['evaluations']:
        if set(row) != {'candidate_id', 'reason', 'score'} or row['candidate_id'] not in ids:
            raise ValueError('Unknown evaluator candidate or field')
        if row['candidate_id'] in scores or type(row['score']) is not int or row['score'] not in {-1, 0, 1}:
            raise ValueError('Repeated candidate or non-discrete evaluator score')
        if not isinstance(row['reason'], str) or not row['reason'].strip():
            raise ValueError('Evaluator must supply a specific reason')
        scores[row['candidate_id']] = row
    if set(scores) != set(ids):
        raise ValueError('Missing evaluator candidate')
    return scores
