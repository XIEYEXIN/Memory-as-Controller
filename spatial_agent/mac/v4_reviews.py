"""Per-candidate VLM reviews or a native JEV discrete decision with fixed feedback."""
import json
import math
import re

import httpx

from spatial_agent.mac.evaluators import english_reason
from spatial_agent.mac.storage import blob

FORMAT = (
    "Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. "
    "Give the decisive assessment in evaluation and one actionable next step in suggestion. "
    "Write each text field as one concise English sentence ending with a period, "
    "at most 18 words and 140 characters. Base advice on the current state; never predict a tool result."
)
TEXT_SCHEMA = {"type": "string", "minLength": 1, "maxLength": 140}
RESPONSE_FORMAT = {"type": "json_schema", "json_schema": {"name": "action_review", "strict": True,
    "schema": {"type": "object", "additionalProperties": False,
               "required": ["score", "evaluation", "suggestion"],
               "properties": {"score": {"type": "integer", "enum": [-1, 0, 1]},
                              "evaluation": TEXT_SCHEMA, "suggestion": TEXT_SCHEMA}}}}
JEV_MODEL = "VideoJev-4B"
JEV_CHECKPOINT = "c423395c-4193-4295-bb59-64673acefb11"
# For each axis: fixed score descriptions for the readout and fixed advice for the planner.
FEEDBACK = {
    "evidence": {
        -1: ("This call offers little relevant new evidence.",
             "Check the evidence chain and choose a tool that targets a missing observation."),
        0: ("The expected evidence gain is uncertain.",
            "Identify what this check could establish beyond the existing observations."),
        1: ("This call can provide relevant missing evidence.",
            "Check whether the returned observation actually resolves the gap."),
    },
    "consistency": {
        -1: ("The call appears invalid or exactly repeats a previous call.",
             "Check the arguments, available variables, and previous calls before selecting another action."),
        0: ("An execution prerequisite remains uncertain.",
            "Verify the required input or variable before relying on this call."),
        1: ("The call appears executable and distinct from earlier calls.",
            "Inspect its actual result before using it in the answer."),
    },
    "sufficiency": {
        -1: ("The recorded observations do not sufficiently support this answer.",
             "Check which evidence is missing and gather it before submitting."),
        0: ("The available record leaves support for this answer uncertain.",
            "Recheck the relevant visual detail or obtain a targeted observation."),
        1: ("The recorded observations support this answer.",
            "Submit the supported answer if it matches the requested quantity or option."),
    },
}


def validate_route(cfg):
    if cfg.mac_evaluator_backend not in ("vlm", "jev"):
        raise ValueError("mac_evaluator_backend must be vlm or jev")
    if not cfg.mac_individual_tool_reviews:
        raise ValueError("The current v4 review schema requires per-candidate evaluation")


def evidence_call(record):
    """Remove proposal commentary from a candidate or a successful historical call in N's view."""
    call = record["call"]
    commentary = {"reason", "reasoning", "rationale", "purpose", "next_goal", "planner_content", "reasoning_content"}
    args = {k: v for k, v in (call.get("args") or {}).items() if k not in commentary}
    return {**{k: v for k, v in record.items() if k not in commentary},
            "call": {"tool": call["tool"], "args": args}}


def parse_review(raw):
    row = json.loads(raw)
    if not isinstance(row, dict) or set(row) != {"score", "evaluation", "suggestion"}:
        raise ValueError("Expected score, evaluation, suggestion")
    if type(row["score"]) is not int or row["score"] not in (-1, 0, 1):
        raise ValueError("Expected an integer score in {-1, 0, 1}")
    for key in ("evaluation", "suggestion"):
        s = row[key]
        if (not isinstance(s, str) or not english_reason(s) or not s.endswith(".")
                or len(s) > 140 or len(s.split()) > 18 or "\n" in s or "\r" in s
                or re.search(r"[!?。！？]|\.\s+(?=\S)", s)):
            raise ValueError(f"{key} must be one concise English sentence")
    return row


async def vlm_review(client, cfg, session, axis, rubric, user):
    messages = [{"role": "system", "content": rubric + "\n" + FORMAT},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]
    raw, _, meta = await client.generate(
        messages, role_params=cfg.evaluator_params, session_id=session, usage_session_id=session,
        response_format=RESPONSE_FORMAT, purpose=axis + "_evaluator", return_metadata=True)
    if meta.get("output_truncated") or meta.get("output_empty"):
        raise ValueError("Empty or truncated evaluation")
    return parse_review(raw)


async def jev_review(cfg, axis, rubric, user, cid, phase, emit):
    scores = (-1, 0, 1)
    options = [f"{score:+d}: {FEEDBACK[axis][score][0]}" for score in scores]
    request = {"state": user, "rubric": rubric, "options": options}
    if cfg.enable_logging and cfg.compact_traces:
        root = cfg.work_dir or 'work_dir/spatial_agent'
        context = {key: value for key, value in user.items() if key != "candidates"}
        emit("jev_request", phase=phase, axis=axis, candidate_id=cid, model=JEV_MODEL,
             rubric_blob=blob(root, rubric), options_blob=blob(root, options),
             context_blob=blob(root, context), candidates_blob=blob(root, user["candidates"]))
    async with httpx.AsyncClient(timeout=cfg.llm_timeout_sec, trust_env=False) as http:
        response = await http.post(cfg.mac_jev_url.rstrip("/") + "/predict", json=request)
        response.raise_for_status()
    body = response.json()
    if (not isinstance(body, dict) or body.get("model") != JEV_MODEL
            or body.get("checkpoint_id") != JEV_CHECKPOINT or body.get("input_mode") != "text_only"):
        raise RuntimeError("Unexpected VideoJev checkpoint or input mode")
    index, probs = body["answer_index"], body["probabilities"]
    if (type(index) is not int or index not in range(3) or not isinstance(probs, list) or len(probs) != 3
            or not all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1 for x in probs)
            or not math.isclose(sum(probs), 1, abs_tol=1e-5)
            or index != probs.index(max(probs))):
        raise ValueError("Invalid VideoJev choice or distribution")
    score = scores[index]
    emit("jev_score", phase=phase, axis=axis, candidate_id=cid, model=JEV_MODEL,
         checkpoint_id=JEV_CHECKPOINT, input_mode="text_only", probabilities=dict(zip(scores, probs)),
         score=score, usage=body.get("usage"))
    evaluation, suggestion = FEEDBACK[axis][score]
    return {"score": score, "evaluation": evaluation, "suggestion": suggestion}
