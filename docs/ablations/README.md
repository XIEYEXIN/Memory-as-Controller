# MaC v3 消融

每组独立对照 v3-lanes。方案定稿后使用同一批 HR-Bench 100 题，解码 seed 42、43、44。

## 1. [v3-History · 历史反馈](v3-History/README.md)

已选动作保留目的 → 真实结果更新执行记录 → Planner 继续提案 → N/G/S 评审 → 选择动作

## 2. [v3-Proposal · 候选提出](v3-Proposal/README.md)

自由首提 → 按工具类别补提或补一个裁剪 → N/G/S 评审 → 选择动作

## 3. [v3-Tool · 工具评审](v3-Tool/README.md)

原生提案 → 程序 G 过滤 → N 联合评工具、S 单独评答案 → 选择动作

## 4. [v3-Stop · 终答复核](v3-Stop/README.md)

原生提案 → 纯答案池先选暂定答案 → 视图核验 → 缺口判定 → 提交或补查一次

## 5. [v3-Rank · 答案排序](v3-Rank/README.md)

原生提案 → 原有评分和恢复 → 普通提交且有多个答案时重排 → 提交
