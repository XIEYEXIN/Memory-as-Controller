"""Spatial v3 evaluator views, rubrics and independent response validation."""
import json
import re
from statistics import mean
from spatial_agent.mac import evaluators
from spatial_agent.mac.memory import metadata_view

N = """你是证据增益评估器N。只判断下一动作能补什么证据，或目前能否结束。
information是实际成功调用及有效结果、实际查询与图像来源。主Agent看过初始关键帧和实际show附件，你只知道其范围。
只用候选的实际调用；不预测结果，不判断可执行性，不把请求中暗含的推测当观察。逐项评分，允许同分。
优先核对对象、时段、单位、否定关系和选项中最强的限定词，再看是否仍有足以改变答案的缺口。
情况 | 工具动作N | 终答N
仅知道主Agent有视觉访问，文字材料无法判断已有画面是否充分 | 有明确新目标+1，价值未知0 | 仅凭未见画面给0
只有静帧与画面内文字，VLM关于听见、对白或心理的解读仍是推测 | 查关键可见条件+1 | 仅以推测证实强限定词-1
问题指定某人、某天、开头/最后一段或事件序号，目前只定位了大致场景 | 核实身份、日期、顺序或边界+1 | 错配或已知缺少关键对应-1
观察只证实同框、相邻或局部动作，选项另要求因果、关系、意图、程度或全片主题 | 查可区分条件或跨段线索+1 | 把弱观察升格为强结论-1
问题涉及计数、先后或变化，手中只有采样出现次数、单侧状态或不同对象 | 查同一对象的边界、前后或计数单位+1 | 把帧数等同事件数、把首次采样当事件起点-1
材料互相冲突、VLM仅作推测、报错/空/截断影响关键结论 | 针对歧义换来源、清晰帧或实际query复核+1 | 靠最新答案、同源重复或工具success强行解决-1
否定题、不可听见的解说、画面文字 | 查可辨别选项的直接视觉线索+1 | 仅凭稀疏未见推断不存在、把图像推断当听到的解说-1
证据具体覆盖关键关联且能区分选项 | 无新目标的同源重复-1；有具体疑点的细查+1 | 终答是提交已有充分证据，给+1；不以终答本身没有新观察扣分
尚缺材料且剩余动作轮足以利用 | 显示相关帧、分割或重建等必要准备+1 | 有明确关键缺口-1
最后一动作轮 | 无下一轮可用的观察或准备-1 | 按现有证据评分，单凭预算不给+1
无明确缺口也无法判定重复 | 具体价值未知0，无关-1 | 足够与否不明0
相关输出：show展示图片，评估器看不到像素；VLM按实际query和帧作答，可能出错。Time换算时间，SAM3给mask，重建提供几何，不能直接证实身份或语义。"""
G = """你是历史一致性评估器G。只判断可执行性及与可靠历史能否确认矛盾。
history是已选调用字段和实际成功/失败、变量、警告、空或截断反馈。主Agent有视觉输入，你只见文字。
优先检查工具契约和明确错误，再检查可靠矛盾。证据是否足够与是否增加信息由另一轴判断。逐项评分，可同分。
情况 | 工具动作G | 终答G
实参/类型/名称错误、越界、使用未产生或回滚的变量 | -1 | 格式无效、没有实际答案-1
合法调用，即使相同帧、重复问题、不是最终答案或历史曾说未见该物 | +1；合法地查找、验证猜测，不需要先证明要找的东西存在 | 有效且无可靠排除+1；无法确定答案不是排除该项
某一具体执行前提未知 | 0，指出该前提 | 存在未解的对象、数值、时段归属冲突0
可靠反馈按原题（含否定、序号、时间及限定词）明确排除结论 | 引用明确错误的前提-1；请求重新检验它+1 | -1
工具调用标为成功，但输出不完整或仅作推测 | 按真实变量与状态判断 | 推测不构成可靠排除；冲突未解0，单纯缺支持不扣分
契约：InputImages[i]按采样列表下标；frame_index是原视频帧号，秒需用fps。InputImages整体不是单图或普通图列表。
vlm.ask_with_thinking/locate使用visual_input和question。受支持的列表、切片或单图按真实接口核查；show也支持这些已解析的图像。"""
FORMAT = """各候选恰好一次，reason用中文1—2句、最多180字符，说明具体条件，不展开思考。reason所述条件必须对应本轴表中score，不把N的收益用于G。只输出紧凑JSON：
{"evaluations":[{"candidate_id":"c1","reason":"具体理由","score":1}]}。score只能是-1、0、1。"""
AXES = ('evidence', 'consistency')


def prepare(state, candidates, cfg, access):
    history = [{k: r[k] for k in ('step', 'call', 'status', 'observation')} for r in state.get('mac_history', [])]
    information = []
    for record in history:
        if record['status'] != 'success':
            continue
        obs = record['observation']
        valid = [q for q in obs['queries'] if not q['output_empty'] and not q.get('error')
                 and not str(q['answer']).startswith('[VLM Error]')]
        if obs['queries'] and not valid:
            continue
        information.append({**record, 'observation': {**obs, 'queries': valid}})
    options = dict(re.findall(r'^([A-Z])\. (.+)$',state['instruction'],re.M))
    actions = []
    for candidate in candidates:
        action = {k:candidate[k] for k in ('candidate_id','call')}
        if action['call']['tool'] == 'ReturnAnswer':
            label = action['call'].get('args',{}).get('answer')
            if isinstance(label,str) and label in options:
                action['answer_text'] = options[label]
        actions.append(action)
    common = dict(question=state['instruction'], candidates=actions,
                  metadata=metadata_view(state['input_metadata']), initial_visual_access=access)
    calls=[c['call'] for c in candidates]+[r['call'] for r in history]
    # Preserve native data-type/geometry contracts, but keep agent planning and
    # cross-verification advice out of the legality-only judge.
    module_calls=[c for c in calls if c.get('tool','').startswith('tools.')]
    contract=evaluators.tool_docs(module_calls,cfg,state['input_metadata'])
    contract += "\nReturnAnswer(answer)提交有效选项；无需额外工具前置。vlm.locate最多8张图，返回定位文字；vlm.ask_with_thinking最多64张图，返回文字。超出上限的输入会裁剪。"
    return dict(evidence=dict(system=N+'\n'+FORMAT, user={**common,'information':information,
                     'remaining_action_rounds':state['max_steps']-state['step_count']}),
                consistency=dict(system=G+'\n'+FORMAT+'\n'+contract,
                    user={**common, 'history':history,'available_variables':sorted(state.get('variable_registry',{}))}))


async def evaluate(client, cfg, session, requests, ids, emit, phase):
    grades = {cid: dict.fromkeys(AXES) for cid in ids}
    schema = evaluators.schema(ids)
    schema['json_schema']['schema']['properties']['evaluations']['items']['properties']['reason'].update(minLength=1,maxLength=180)
    for axis in AXES:
        req = requests[axis]
        messages = [dict(role='system',content=req['system']),dict(role='user',content=json.dumps(req['user'],ensure_ascii=False))]
        for attempt in (1,2):
            raw, _, meta = await client.generate(messages, role_params=cfg.evaluator_params,session_id=session,
                usage_session_id=session,response_format=schema,purpose=axis+'_evaluator',return_metadata=True)
            try:
                if meta.get('output_truncated') or meta.get('output_empty'):
                    raise ValueError('Evaluator output empty/truncated')
                parsed = evaluators.parse_scores(raw,ids)
                if any(len(v['reason'])>180 for v in parsed.values()):
                    raise ValueError('Reason exceeds 180 characters')
            except (ValueError,KeyError,TypeError) as exc:
                emit('evaluator_error',axis=axis,attempt=attempt,phase=phase,error=str(exc))
                continue
            for cid in ids:
                grades[cid][axis] = parsed[cid]
            break
    return grades


def aggregate(row, axes=AXES):
    values = [row[a]['score'] for a in axes if row[a] is not None]
    return mean(values) if values else None
