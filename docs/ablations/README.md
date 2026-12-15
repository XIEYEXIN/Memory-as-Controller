# MaC v3 消融

## 1. [v3-fixed · 固定方向多采样](v3-fixed/README.md)

对照组为 [v3-lanes](../v3-lanes/README.md)。首提自由选择工具或答案，随后依次按定位、局部查看、自由补充、读取与测量、相似度比较五个方向补提。只有自由补提允许提出终答，所有补提均可放弃。已入池工具覆盖的类别跳过。

所有候选均来自 Planner。基础打分、N/G/S、选中动作的短评和单次恢复保持一致。

[五次补提](v3-fixed/README.md#2-五次补提) · [逐项评审](v3-fixed/README.md#3-逐项评审) · [决策](v3-fixed/README.md#4-决策与下一轮) · [恢复](v3-fixed/README.md#5-恢复重答)

## 2. [v3-program-g · 程序校验 G](v3-program-g/README.md)

v3-lanes 原样提案 → 程序检查契约、图片 ID、坐标和完全重复 → 对剩余工具逐项评 N，对答案逐项评 S → 比较工具 z + 2N 与答案 z + 2S。恢复动作也要通过校验。没有 G 模型分数或短评。

[程序校验及评审](v3-program-g/README.md#3-工具与答案评审) · [决策](v3-program-g/README.md#4-决策与下一轮) · [恢复](v3-program-g/README.md#5-恢复重答)

## 3. [v3-joint-n · 联合四档 N 与加权决策](v3-joint-n/README.md)

v3-lanes 原样提案 → 所有工具共用一次四档 N 请求，每项各自评模型 G → 答案逐项评 S → 比较工具 z + 2.25N + 0.75G 与答案 z + 2S。该组合同时改变 N 的输入组织、分档和决策权重，独立于消融 1 和 2。

[联合 N 及输出约束](v3-joint-n/README.md#3-工具与答案评审) · [决策](v3-joint-n/README.md#4-决策与下一轮) · [恢复](v3-joint-n/README.md#5-恢复重答)

## 4. [v3-stop · 终答复核](v3-stop/README.md)

v3-lanes 原样提案 → 混合池逐项复核答案，纯答案池只复核基础分首选 → 纯答案池有可核验缺口时强制补提一个工具 → N 和 G 均为 +1 才执行，否则保留暂定答案。新 S 不使用问答示例。

[混合评审](v3-stop/README.md#3-逐项评审) · [纯答案池](v3-stop/README.md#6-纯答案池) · [强制补查](v3-stop/README.md#7-强制补查)
