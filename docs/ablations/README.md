# MuSEAgent · 五组独立的 v3 消融

[正式 v3 完整提案请求](current.md) · [正式 v3 完整评审与基础分请求](judges.md) · [独立方案 BG-MaC](../belief-gated/README.md) · [Gemini 原分析](../analysis/README.md)

**设计稿，等待人工审核。** 每行分别从同一个 `v3-lanes` 出发，互不叠加。编号用于讨论，尚未注册为命令行选项。组合消融只能将差异归因到整组，不能分辨其中每个子项的贡献。

| 编号 | 唯一研究问题 | 组合来源 | 改动在哪一环 | 最需要排查的副作用 |
|---|---|---|---|---|
| v3-History 历史反馈 | 能否沿着原目标跨轮取证？ | G1、E6、R2 | 只改变下一轮 Planner 能读到的历史 | 错误目标被保留 |
| v3-Proposal 提案覆盖 | 能否提出一个真能补证的替代工具？ | G2、G4 | 只改变补提 | 无用工具挤掉合理终答 |
| v3-Tool 工具评审 | 能否在已有工具里选得更好？ | E1、E2、E5 | 程序查合法性，N 比较取证价值 | 硬过滤误杀、候选顺序偏差 |
| v3-Stop 终答复核 | 想结束时，是否有具体理由再查一次？ | E3、E4、R1 | 只改纯答案池的终答与恢复 | 额外取证将对答改错 |
| v3-Rank 答案排序 | 已决定结束后，哪个已有选项更可信？ | G5、E5、第 5.3 节 最小改动 | 只重排普通提交的答案 | 直接读出的字母偏好与原生作答不一致 |

推荐先看 v3-Proposal 和 v3-Stop，前者尝试补齐可用工具，后者检查没有工具可选时如何结束。v3-Rank 可先做固定历史回放。

## 共同对照

- 模型为 Qwen3.5-9B Instruct，关闭 thinking。沿用原图处理、11 个原生函数、相同选项顺序、20 步预算和解码种子。ReAct 使用[修订协议](../../README.md#react-基线)。所有成绩均需区分实际重跑与固定历史回放。
- 除下文明确替换的部分外，首提 T=0，补提 T=1，最多 6 次尝试、4 个不同候选。原生函数组占一个候选，每个函数占一步。证据充分才可以回答。没有强制每轮生成答案的字段。
- 现行分数为 $z_i+2F_i$，其中 $z_i$ 为同一前缀后规范动作 JSON 的平均 token logprob。工具的 $F_i$ 取有效 N/G 的平均，答案用 S。评审 T=0.1，失败独立重试一次。空池或全部适用轴均为 −1 时 T=0.5 重提一次，原有恢复动作直接使用。达到预算后沿用 v3 的 fresh no-tool。
- 下面给出每个版本**全部新增或替换的英文文本**。共用的 system、题目、图片、历史、工具 schema、各轮固定文字、N/G/S 和恢复包按页首两份完整请求拼接。花括号标记动态内容。评审看不到标准答案或候选的未来工具结果。
- 六种子审查覆盖 5,976 个题次、15,288 个非空池。纯答案池有 6,282 个，其中 4,940 个只有一项。2,873 个混合池最终有 63 次提交答案，含恢复。故仅重排字母能触达的问题有限。以下观察均来自旧轨迹，尚无六个新方案的准确率。

## v3-History　已选动作目的与执行后事实

**改变历史，不改变本轮的候选生成要求。** 只保留已选工具回复原有 assistant 正文的首个完整英文句子，上限 64 tokens，太长或为空就省略。标注为模型自己的计划。恢复工具同样处理。不要让模型事后补写理由。取消最近两组 REVIEW 注入，改为按步骤覆盖更新的事实记录。

| 读取者 | 新内容 |
|---|---|
| 下一轮 Planner 和恢复 Planner | 原始调用与返回、已选工具的原文摘句、当前事实记录 |
| 动作基础分 | 原图、题目、已执行函数和真实反馈，剔除计划摘句和新增事实，沿用对照的基础分前缀及其原有 REVIEW |
| N/G/S | 仍只读对照中各轴的历史字段。无计划摘句或其他轴意见 |

**历史 assistant 正文模板**

```text
Previous plan (unverified): {selected assistant sentence}
```

**在每轮最后一条真实反馈之后、EARLY 之前追加一条 user。一次只放最新快照。**

```text
Use the execution record below to track what was actually checked. A previous plan describes an intention. Empty detections leave the target unresolved. A caller-supplied label is not an observation. Use the original and returned images for visual details.
Execution record:
{one line per executed tool}
```

**程序生成的行样例**

```text
[1] localize_objects on img_0 | detector | empty | 0 boxes
[2] crop on img_0 | pixels | returned img_2 | box=[0.18,0.25,0.39,0.47]
[3] ocr on img_2 | OCR | empty | no text returned
[4] visualize_regions on img_0 | caller annotation | returned img_3
```

区分 empty、failed、returned。保留实际错误，不把模型自填标签、检测目标或建议记成事实。评估空检测后立即提交的比例、后续取得有效观测的比例及最终正确率。

## v3-Proposal　按工具类别补提，必要时由程序补一个候选

保留原生 T=0 自由首提。下面五个槽替换原 ALTERNATIVES 与 LANES，依次为定位、局部查看、自由、读取或测量、比较。已被池内工具覆盖的受限类别跳过。自由槽可回答，分类槽不得回答。所有工具组依然用原生 tool_calls，不增加选项偏好或假设字段。

**受限补提的完整 user 模板**

```text
Propose one useful next check in the assigned family. Every function in a group must belong to that family. Use native function calls. Choose a check that can resolve a specific missing observation using inputs already available. If this family cannot help, return NO_ALTERNATIVE alone. Do not submit an answer.
Assigned family: {family instruction}
Earlier proposals are unexecuted:
{accepted actions as canonical JSON}
```

**四类的完整替换文本**

```text
Locate or re-query the target with localize_objects. After an empty detection, try a different visible description only if it can still identify the requested target.
Inspect the region or its context with crop, zoom_in, or visualize_regions. A new drawing alone does not reveal detail.
Read, measure, or compute with ocr, estimate_region_depth, estimate_object_depth, or calculator. Use only existing inputs.
Compare available inputs with get_image2images_similarity, get_image2texts_similarity, or get_text2images_similarity. Specify the comparison that matters to the question through the arguments.
```

**自由补提的完整 user**

```text
Propose one distinct next action. Use native tool calls to check a useful unresolved detail, or use the requested Answer: format if the evidence is sufficient. Return NO_ALTERNATIVE alone if there is no useful alternative.
Earlier proposals are unexecuted:
{accepted actions as canonical JSON}
```

**程序候选**　上轮仅在定位成功、有唯一目标框、来源可追溯、估计线性细节增益大于 1.3 时，用原图坐标宽高各扩大 20% 的 crop 替代局部查看槽。边界裁到 [0,1]。已有相同视野或映射不确定时走正常补提。空定位交给定位槽，不编造同义词或坐标。程序候选同样占一个位置、做基础分和 N/G，只执行选中项。

**要看什么**　原 2,116 次非空定位有 836 次只有一个框。这个数量只是程序补提的初步上界。分别看不同可用工具类别数、实际选中并取得新观测的比例、正确答案首次提出的轮次及平均轮数。

## v3-Tool　程序校验 G 与工具收益 N

提案、答案 S 和原生终答方式保持原样。对工具组逐函数检查 schema、输入 ID、坐标范围与顺序、参数类型、步数、历史完全重复。无效组整组剔除，上一轮因瞬时故障失败的同一请求允许重试一次。仅相似的视野保留给 N。错误送入现有恢复包。恢复工具也必须合法，不自动修改坐标。

**N 改为同轮工具合评。每个 ID 恰好一条，终答不入请求。** 由程序提供新视野、相对已看视野的细节增益、目标覆盖、来源、空结果和剩余步数。无法确定记 null。输入顺序固定，另用候选逆序回放检查顺序偏差。

```text
Assess the expected evidence gain of each unexecuted tool action for this image question. A group is one action. Use the successful observations, execution statuses and measured view features. Identify the missing fact each action could resolve. Score each action independently, even when several actions deserve the same level.
3 = Directly checks a decisive unresolved detail with a suitable input or a clearly better view.
2 = Supplies a necessary intermediate observation that a later step can still use.
1 = A relevant recheck with uncertain additional value.
0 = Irrelevant, already resolved, purely decorative, or unusable within the remaining steps.
A detector query, a supplied label and a similarity score do not establish what an unseen image says. Do not penalize a useful intermediate step for failing to solve the entire question.
Return one JSON object with a reviews array. Include each candidate_id exactly once. Each item must contain candidate_id, level, evaluation and suggestion. Use one short English sentence per text field.
```

```json
{"question":"{question and options}","information":[],"remaining_action_rounds":18,"candidates":[{"candidate_id":"0","call":{"tool":"ocr","args":{"image":"img_2"}},"features":{"source":"crop","gain":2.1,"coverage":null,"previous_empty":false}}]}
```

**决策**　G 仅过滤。通过的工具 $F_i=2\,level_i/3-1$，仍按 $z_i+2F_i$ 与原 S 分的答案比较。最低档可以触发原全负恢复。映射是预设尺度，未做概率校准。解析只严格检查 ID 与分值，句末标点不影响分数。只重试缺项一次，仍缺记 null，沿用基线的无有效分值处理。按原字段给已选工具回填 N 的两句短评，G 无模型短评。

**要看什么**　越界及重复执行率，描框和实际放大同池时的选择，混合池中终答被保留的比例。程序 G 去掉了合法性加分，可能整体改变工具和答案的相对偏好。

## v3-Stop　仅在纯答案池检查有无可补的证据缺口

工具池与混合池完全沿用 v3。纯答案池按基础分确定暂定答案。取消该分支的逐答案 S 加分、四组示例和全负换字母恢复。仅当存在已执行的相关局部视图时，先给核验器看最近一张真实局部图和题目，不提供 Planner 的答案或理由。

**视图核验 system**

```text
Inspect only the supplied view for the visual detail requested in the question. Mark visibility as clear, partial, absent, or unknown. Describe only what is directly visible in one short English sentence. If the question requires context outside this view, mark it partial or unknown. Do not choose an option. Return JSON with visibility and observation.
```

**视图核验 user**　题干、选项和一张真实附件，缺少可用的局部图时跳过。缺口判定的 user 包含题目、暂定答案、执行记录、视图核验结果或 null、剩余步数和可用图像 ID。

**缺口判定 system**

```text
Check whether a specific missing fact can still be tested with one available tool. The main agent has seen the original and returned images. Missing text alone cannot establish missing visual evidence. A partial view alone cannot invalidate an observation from another view.
Request a check only when the missing fact could change the answer and a specific feasible tool can test it. Otherwise allow submission. Never suggest a different option.
Return JSON with check (boolean), gap (one short English sentence or null), and tool (one registered name or null).
```

**仅在 check=true 时的重提 user**

```text
Test the unresolved fact below using one native tool call. Use only available inputs. If no useful check is possible, return NO_ALTERNATIVE alone. Do not submit an answer.
Unresolved fact: {gap}
Suggested tool: {tool}
```

每题至多一次这种额外取证，T=0.5。经原接口校验、G=+1 且 N=+1 才执行。无可用工具、缺分、预算不足两步或已用过这次机会则提交原暂定答案。执行后让 Planner 在新观察下重新提案。记录继续之前的暂定选项，统计改对与改错。复核意见不能直接改答案字母。

## v3-Rank　只重排已入池答案

原 v3 先正常决定工具还是终答，保留全部评审与恢复。仅当普通决策已选择提交、且池内至少两个不同终答时启用。单答案、恢复和工具胜出的轮次完全不变。保留原图和真实历史，不传本轮未执行的候选或评分。

**额外 user**

```text
Answer now based on the evidence so far.
```

**未结束的 assistant 前缀，冒号后无空格**

```text
Answer:
```

只读取池内合法选项带前导空格的字母条件 logprob $\ell_i$。按以下分数重排已有选项。

$$
d_i=\ell_i+0.4\,S_i.
$$

0.4 是初始值，不代表实测最优。S 用原始三档。任一待比较答案缺 S 就整池只比较字母，记录缺失。若字母概率取不全，保留原选择。S 的分数格式校验沿用原版，使变化仅来自排序。E5 在此仅处理比较时缺失的轴，不以测试集均值填分。

在 6,282 个纯答案池中，只有 1,342 个含多个选项，且其中部分还会走恢复。先对可重建的末轮做固定候选回放，按改对、改错、依旧错误分列。v3-Rank 不影响停止时机。

## 哪些放到独立方案

- 并行独立补提 G3 与 v3-Proposal 的分方向补提互相替代，保留在 BG-MaC 中。G5 读取全部选项、R3 显式停止和完整的分层决策也放到该方案。
- R4 更改硬预算或耗尽后带历史作答会改变基线协议，本轮不采用。E4 仅在 v3-Stop 核验已执行视图，不预执行未选工具。分辨率维持当前设置。
- 优先比较各基准跨种子平均准确率和平均动作轮数。固定历史回放只能说明当轮选择会怎样变。历史题用于开发诊断，确认泛化需要未参与设计和校准的题目。
