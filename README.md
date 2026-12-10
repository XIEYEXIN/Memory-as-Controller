# Fresh no-tool

题目、选项与有序关键帧 → 原生视觉回答 → 提取 boxed 答案；动作轮数为零。对单视频使用 protocol/dataset.json，对 CVBench 使用 protocol/cv.json 与 cv-overlay。

```bash
python -m spatial_agent.entrypoints.run --dataset protocol/dataset.json --model protocol/model.json --work_dir results/local
```

## 完整提示词

<details>
<summary>system</summary>

````text
You are an expert visual spatial reasoning assistant.

You will be given one or more images (video frames) and a question about spatial relationships, motion, geometry, or scene understanding.

**Instructions:**
1. Carefully examine ALL provided images.
2. Reason step-by-step about the spatial relationships, motion, distances, orientations, or other relevant aspects.
3. After your reasoning, place your final answer inside \boxed{}.
   - Multiple choice: \boxed{B}
   - Numerical: \boxed{3.5}
   - Word or phrase: \boxed{left of the table}

Important:
- Consider temporal ordering of frames (earlier frames come first).
- Pay attention to camera motion, object motion, and spatial layout.
- If frames show a video sequence, reason about how objects and the scene change over time.
- Base your answer ONLY on what you can observe in the images.
````

</details>

<details>
<summary>user</summary>

````text
{ordered image attachments}
{question and options}

Think step-by-step, then place your final answer inside \boxed{}.
````

</details>
