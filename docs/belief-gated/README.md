# Belief-Gated MaC

**方案 A · MuSEAgent 图像问答设计稿**　[五组 v3 消融](../ablations/README.md) · [Gemini 原方案](../analysis/README.md#8-最值得优先尝试的三套完整方案) · [原生接口和工具定义](../ablations/current.md)

**状态**　等待人工审核。本文规定预期行为、消息及待校准量，尚无 BG-MaC 实测结果。算例用手设数字解释分支。

## 1. 一个例子看懂核心改动

图片里有一块小标牌，模型觉得 B 最像。它还可以放大标牌、给原图画框或者读取上一轮的局部图。BG-MaC 先估计这个选项倾向有多可靠，再判断哪项工具能减少现有不确定性。

- 如果 B 与其他选项差距很小，且刚好有一张清晰的标牌裁图可以做 OCR，就去读字。
- 如果当前观察对 B 的支持很强，而继续调用只会重复标记同一个区域，就提交 B。
- 如果模型对 B 没把握、候选里也没有有效工具，就让 S 指出一个可执行的检查。S 只能促成一次补证，不能提议把 B 改成 C。

每轮都可以估计选项偏好。**读取偏好不会生成可执行的 ReturnAnswer，也不会进入工具评分池。** 只有停止分支能提交答案。

| 环节 | v3-lanes | BG-MaC |
|---|---|---|
| 记忆 | 执行历史和最近两组执行前短评 | 执行历史、已选目标和按来源记录的执行事实 |
| 提案 | 首提 + 最多五次看见前案的逐次补提 | 原生首提 + 三条同前缀独立续写 + 条件式程序补提 |
| 合法性 G | 逐工具模型打分 | 程序过滤 |
| 增益 N | 每个工具单独打 −1/0/+1 | 一次评齐合法工具，分级后结合可计算特征校准 |
| 充分性 S | 每个答案分别评分，带四个示例 | 低置信度准备结束时检查可核验缺口，无示例 |
| 停止 | 工具与答案在同一池竞争 | 先判断是否值得查，再在工具内排序 |
| 答案 | 规范 JSON 基础分叠加 S | 默认提交 Planner 在全部合法选项中的最高概率项 |
| 恢复 | 全负或空池后 R 直接执行 | 只重提工具一次，合法且经 N 评估才可执行 |

## 2. 一轮完整流程

```mermaid
flowchart TD
    A[原始题图与选项、真实工具历史、证据记录] --> B[读取各选项的条件概率 q 和最大值 p]
    B --> C[自由首提与三个独立补提]
    C --> D[条件式补一个裁剪候选、去重、程序 G 校验]
    D --> E[合并 N 评审合法工具，计算各工具预期收益]
    E --> F{最大收益超过阈值且工具可用？}
    F -->|是| G[仅在通过阈值的工具间排序]
    G --> H[执行一个候选组，写入真实反馈]
    H --> I{20 步是否耗尽？}
    I -->|否| A
    I -->|是| J[协议兜底，标记 forced]
    F -->|否| K{置信度偏低且还能补证？}
    K -->|否| L[提交 q 最大的选项]
    K -->|是| M{S 找到具体可查缺口？}
    M -->|否| L
    M -->|是| N[复用针对该缺口的工具或只重提一次工具]
    N --> O{程序 G 合法且 N 确认有用？}
    O -->|否| L
    O -->|是| H
```

普通控制函数只接收本轮之前的真实历史。未选工具不执行，只有已选工具产生的新观察可以改变下一轮的选项分布。上图假定概率和服务正常，异常分支见第 8 节。

## 3. Planner 能看见什么

沿用 [MuSE 原生 system、题面格式和 11 个函数契约](../ablations/current.md)。Qwen3.5-9B Instruct，所有角色 `enable_thinking=false`。原始图片尺寸策略、工具后端、选项顺序与修订版 ReAct 相同。模型看到原图、已执行调用、文字返回和派生图。每轮再加一份程序更新的证据记录。不给模型看金标、未选动作的推测、上一轮分数或未来观察。

### 证据记录

每个已执行工具占一行。事实直接从执行状态和返回值生成。计划文字只跟随已选 assistant 消息。空结果和调用失败分开。由模型提出的缺口单独标明，不能升级成事实。以下是虚构格式示例。

```text
Execution record:
[1] localize_objects(img_0) | detector | empty | boxes=0
[2] localize_objects(img_0) | detector | found | box=[0.32,0.25,0.51,0.45]
[3] crop(img_0) | pixels | returned=img_3 | source_box=[0.30,0.23,0.53,0.47] | estimated_gain=4.2
[4] ocr(img_3) | OCR | empty | text=""
Open check (unverified): Determine whether the lettering is visible in a wider view.
Remaining tool steps: 16
```

`visualize_regions` 的文字标为 caller annotation。由坐标计算的关系标为 image plane only。OCR 字符串和检测框保留原来源。执行后重建一份记录，避免把多份快照追加到对话里。最近的原生工具返回和图片仍可见。

### 提案请求

首提 T=0，另一次请求 T=0.8、n=3。两次请求使用同一份历史和工具定义，不拼入首提内容。三条续写彼此独立。请求种子由解码 seed、题号、步号和阶段派生。请求索引与响应 choice.index 一起保存。这里的 0.8 是设计初值，Gemini 的 A 指定了并行三条，未单独固定该温度。

**user · 接在真实历史后**

```text
{execution record}
Choose the most useful next action for the image question. Use a native tool call or a group of calls when it can resolve a specific uncertainty. For a tool action, state its purpose in one short English sentence before the call. Use only available inputs. A failed or empty search leaves the target unresolved. Caller annotations describe requested regions, not verified image content.
If the original or returned images and observations already support an answer, you may answer in the requested Answer: format. Do not invent a tool call merely to fill a slot.
```

保留原生工具调用或独立 `Answer: B`。不要求一条回复列出多个动作备选。多个原生函数仍合成一个候选。解析到的自由回答只记录为 Planner 自发的拟答信号，不直接结束、不作为 N 的输入，也不覆写字母分布。首版移除早八步偏好和 v3 的五条补提方向，停止由第 6 节控制。

## 4. G5 读取选项偏好

共用第 3 节的真实状态，不加提案要求，不传工具定义或当轮候选。最后两条消息如下。

**user**

```text
{execution record}
Answer now based on the evidence so far.
```

**未结束的 assistant**

```text
Answer:
```

前缀到冒号为止。设 $K$ 是本题合法选项集合，$\ell_k$ 是下一位置选项 token 的条件 logprob。温度 $T_c$ 控制校准，独立于生成温度。

$$
q_t(k)=\frac{\exp(\ell_k/T_c)}{\sum_{j\in K}\exp(\ell_j/T_c)},\qquad
k_t=\arg\max_{k\in K}q_t(k),\qquad p_t=q_t(k_t).
$$

- 本机 Qwen3.5-9B 分词器下，冒号后带前导空格的 ` A` 到 ` N` 分别为单 token。每次仍须核验完整渲染后的 token 边界。多 token 标签需要求整个标签的条件对数概率之和。
- 优先读出同一位置全部合法字母的 logprob。仅有 top-1 或一个实际 token 的 `prompt_logprobs` 无法还原其他选项。若服务没有覆盖全部字母，逐个拼接选项后缀，核对公共前缀并读取真实 token。任何字母缺失均不可当零概率。
- 模型在给定选项里偏好某个字母，不保证它看清了图。用与评测题图隔离的开发数据拟合 $T_c$，检查可靠性分箱、ECE 和直接读出答案的准确率。统一用字母顺序处理精确同分，并单独统计。
- 默认 $w=0$，不做外部投票。提交时选 $k_t$，允许它与自由提案中的字母不同。记录这种分歧造成的改对和改错。**这是与 v3-Rank 的重要差别，后者只在池内重排。**

## 5. 从提案得到可用工具

### 程序补提和 G

1. 保留去重后的原生工具组。相同函数、源图、实参的精确重复合并。只在同一源图、同一操作及其余参数相同的条件下对接近重合的框去重。候选间 IoU 大于 0.7 为起始标准。扩大视野补全目标或来源关系不明时保留。
2. 上轮真实定位恰有一个可用目标框时，若估计图像细节增益大于 1.3，补一个宽高各扩大 20% 的原图 crop。最多增加一项，总池最多五项。多框歧义不自动挑选。坐标沿父图裁剪关系换算，无法核验时跳过。无框时保留 empty，允许恢复请求重新描述目标。
3. G 用函数契约、图像 ID、参数类型、归一化坐标次序和剩余步数做硬校验。组内任一项无效则整组排除。禁止引用尚未执行的其他候选产生的图片。未改变输入的已成功调用不再执行。错误原因提供给一次性补提。
4. 记录每个候选的实际来源、新颖度、目标框覆盖率、最近空检及剩余步数。线性细节增益用同一目标在预处理后的估计有效像素尺寸相对已有最佳视图计算。缺少几何关系时记 null。单纯插值放大不计为新细节。

### N 一次评齐所有合法工具

N 只接收文字、来源和程序测得的特征。它看不到 Planner 的候选正文、拟答、概率、其他评审及像素。空工具池直接转停止判断。否则用 T=0.1、最多 4096 tokens 和 JSON 约束请求一次。

**system**

```text
Evaluate the unexecuted tool actions for the current image question. Estimate whether each action could resolve a specific remaining uncertainty. Treat a group as one action. Read the execution record, measured view features and remaining steps. Use the same scale for every candidate. Ties are allowed.
3 = Directly tests a decisive missing fact using a suitable source or a substantially clearer view.
2 = Provides a necessary intermediate observation that can still be used in a later step.
1 = A plausible recheck with uncertain additional information.
0 = Already resolved, irrelevant, purely decorative, or unusable with the remaining steps.
A supplied label is not a detection. An empty detection does not establish absence. Similarity is not transcription. An image ID gives provenance, not pixel content. Do not assume a result before execution.
Return a JSON object with a reviews array. Include each candidate_id exactly once. Give target, location_source, distinguishes, level and one short English sentence in evaluation. Use detector, given, guess or none for location_source. Use an empty list if the affected options cannot be identified.
```

**user 的字段及输出示例**

```json
{
  "question": "{question and options}",
  "record": ["{execution facts}"],
  "remaining_steps": 16,
  "candidates": [
    {"candidate_id":"0","call":{"tool":"ocr","args":{"image":"img_3"}},"features":{"gain":4.2,"target_coverage":0.97,"max_prior_iou":0.2,"previous_empty":false}}
  ]
}
```

```json
{"reviews":[{"candidate_id":"0","target":"lettering","location_source":"detector","distinguishes":["A","B"],"level":3,"evaluation":"The crop isolates the lettering needed to distinguish the options."}]}
```

保留成功项，重复 ID 或非法 level 仅重试受影响项一次。评价句末格式不抹去合法评分。仍缺分记 null，并标明插补来源。普通排序允许回退到独立开发集对相应工具类别估计的平均收益。缺分不能触发强制补证。没有有效校准映射时只能做演示，不能汇报概率决策成绩。

### 如何得到收益估计

$\hat\rho_a$ 表示动作能解决关键不确定性的估计概率。初版对 N 档位做单调分箱，辅以可核实的图像细节增益、覆盖率与最近空结果。不同工具共享通用特征，不输入基准名、题号或答案。用独立开发轨迹人工标注关键事实是否得到核实，再估计核实后 Planner 读对的比例 $\kappa$。无人工标签时只能把执行前后由错变对当作代理目标，此时直接估计联合改善概率，不能再重复乘 $\kappa$。

历史执行过的工具具有选择偏差，未执行的候选没有真实收益标签。需保留独立对照题检验校准。单纯置信度升高不等于题目更可能答对。

## 6. 三层决策函数

### 第一层 · 值不值得继续查

$$
V_t(a)=\hat\rho_a(1-p_t)\kappa,\qquad
\text{继续取证}\iff r_t>0\ \land\ \max_{a\in\mathcal T_t}V_t(a)>\lambda.
$$

$r_t$ 为剩余工具步数。$\lambda$ 是值得再做一次检查的最小预期收益。取值越大越倾向停止。等于阈值、没有可用工具或所有候选均未过线时进入拟停止分支。首版固定阈值，暂不使用动态预算。这个近似只估计把错答修正的收益，未扣掉工具可能诱导原正确答案改错的风险，后者必须单独统计。

### 第二层 · 继续时选哪个工具

只在通过第一层收益阈值的可用工具集合 $\mathcal U_t$ 中排序。这个限制避免某个工具让系统决定继续，最后却执行了低于阈值的另一项。

$$
\pi_0(a\mid\mathcal U_t)=\frac{\exp z_a}{\sum_{b\in\mathcal U_t}\exp z_b},\qquad
a^*=\arg\max_{a\in\mathcal U_t}\left[\log\pi_0(a\mid\mathcal U_t)+\beta\log\max(\hat\rho_a,\epsilon)\right].
$$

按 Gemini 的方案，用公共图文前缀重算动作条件分数。$z_a$ 对工具名、图像 ID、查询及其他决定操作的参数值 token 求和，固定 JSON 标点不计。相同工具和输入只有框不同时，在同一组内另用坐标 token 平均 logprob 破同分。记录 token 边界，无法分离时整轮标记异常，不混用两种基础分。若只有一项，无须重算工具先验。$\beta$ 只控制工具之间的选择，不决定是否停下。

### 第三层 · 停止时提交什么

高置信度 $p_t\ge\tau$ 直接提交 $k_t$。低置信度时仅允许 S 请求一个可检验的补证步骤。无此步骤就提交 $k_t$。S 不给任何备选字母加减分。$\tau$ 只影响拟停止后的复核，不覆盖第一层已经通过的工具。

**手算例子**　假设 $\hat\rho=0.7$、$\kappa=0.8$、$\lambda=0.10$、$\tau=0.75$。

| 最佳选项概率 | 最佳工具的预计收益 | 决策 |
|---:|---:|---|
| 0.55 | 0.252 | 继续，按工具分选择 |
| 0.90 | 0.056 | 拟停止且置信度高，直接提交 |
| 0.60 | 0.032，假设本行最佳工具仅有 $\hat\rho=0.1$ | 低置信度拟停止，调用 S |

若有两件工具都过线，先验分别为 0.6 和 0.4，收益概率分别为 0.35 和 0.70。取 $\beta=1$ 时，两项未归一权重为 0.21 和 0.28，执行第二项。这些数字是算例，正式阈值只在独立开发集选择。

## 7. S 和一次恢复

只有拟停止、$p_t<\tau$、尚有足够预算且本轮未恢复时触发 S。S 不附四组示例。它可以读取暂定答案、真实记录和可用工具名，不能用“没有文字记录”推断原图不可见。

**S system**

```text
Decide whether one concrete, feasible check is needed before submitting the provisional answer. The main agent sees original and returned images. You see text and image references only. Do not infer that a visual detail is missing just because it was not transcribed.
List only facts necessary for this question. Mark each as tool_text, planner_visual_only, or unsupported. Request a check only for a consequential unsupported fact that an available tool can test using existing inputs. A failed or empty search is not proof of absence.
Never propose a different answer. Return JSON with facts, check, gap and tool. Each fact has text and source. When no useful check exists, set check to false and gap and tool to null.
```

**S user 和输出示例**

```json
{"question":"{question and choices}","provisional_answer":"B","record":["{execution facts}"],"available_images":["img_0","img_3"],"available_tools":["{registered names}"],"remaining_steps":4}
```

```json
{"facts":[{"text":"The full lettering is still unresolved after the failed read.","source":"unsupported"}],"check":true,"gap":"Read the missing end of the word.","tool":"crop"}
```

如果 S 指向现有工具，要求其确实针对该缺口且 N 有效、level 至少为 2。否则只重提一次工具，T=0.5，原生函数接口，限定工具回复。重提必须重新通过 G 与 N。这个分支允许越过收益阈值一次，记录为 S 触发的额外取证。已检查过相同缺口而无新来源时禁止反复触发。单轮不可递归。

**恢复 user**

```text
{execution record}
Generate one native tool call to check the unresolved fact below. Use an available input and address the stated gap directly. Do not answer the question, repeat an unchanged failed check, or assume a future result.
Missing fact: {gap}
Suggested operation: {tool}
Rejected calls and validation errors: {failed actions and errors}
```

## 8. 边界条件和协议

| 情形 | 行为 |
|---|---|
| 全部提案都回答或全部工具非法 | 工具池为空，按拟停止处理。若置信度低仍可通过 S 补证 |
| S 不支持补证、输出缺失或只有泛泛建议 | 不产生新工具，保留原选项。单独记录缺失 |
| 恢复未提出工具、G 拒绝或 N 过低 | 本轮不再恢复，提交原选项 |
| 工具无结果 | 写入 empty 或 failed，保留查询输入与实际错误。下一轮重新读取选项偏好 |
| 选项 token 不完整、前缀不一致 | 修复请求或记错误，禁止用部分字母重归一化 |
| 预算不足以完成某组 | 整组排除。无剩余步数时按统一硬上限走 fresh no-tool |
| 网络或推理服务失败 | 保留断点，不将故障当成低收益、低置信度或错误答案 |

**与原提案的明确取舍**　保留方案 A 的首提加三条补提、程序合法性、合并 N、证据记录、可核验缺口和分层决策。首版不加入方案 B 的未选工具预执行，不用 R4 改变 20 步或兜底输入。只在过线工具中排序、相同缺口去重是本项目的具体化约束。阈值、温度校准和目标成功率均待验证。

## 9. 怎样判断这个设计值得保留

1. 先验证字母概率是否完整、原生带分析回答与直接读出相差多少、选项置信度是否随正确率单调变化。按图片划分开发与验证集合，同图不同种子不能跨集合。若分箱无单调性或校准后 ECE 仍超过 0.15，暂停基于绝对概率的停止规则。
2. 对实际执行的工具检查 N 分档与有效取证的对应关系，记录高分无效、低分有效和程序校验误杀。仅凭未选候选回放不能证明取证收益。
3. 完整同题重跑修订版 ReAct、v3-lanes 和 BG-MaC。对照 no-tool，汇报跨种子平均准确率、平均动作轮数、正常提交与兜底分数，并分别统计第 0 步停止、S 额外查证、选项由错变对及由对变错。
4. 主要目标是在跨基准平均准确率上改善，并控制平均动作轮数。不能以减少空池、提高置信度或修好个别劣势题代替最终结果。
