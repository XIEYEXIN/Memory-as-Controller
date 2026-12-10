"""Independent evidence-gain and execution-consistency evaluators."""
import json
import re
from spatial_agent.mac.memory import views, metadata_view


EVIDENCE_PROMPT = """Judge only whether each proposed action can add evidence useful for the question. information contains successful calls and their effective results. planner_content records the purpose and plan before execution, not an observation. Never infer that a proposed call has succeeded.
The main agent also sees initial frames and show attachments. If sufficiency depends on images you cannot inspect, score 0.
+1 for a specific missing observation, necessary intermediate input, refinement or targeted check. Score 0 if its gain is unclear; identify the uncertainty. Score -1 for an irrelevant action or repetition after enough information on the same target.
One call need not solve the whole task. The same frame and query with a clear prior answer scores -1; a new relevant attribute can score +1. Images, masks and reconstruction are preparation, not semantic identification. Distinguish pixels, normalized coordinates, camera and world coordinates. Sparse non-detection does not prove absence. Repeated observations are not independent votes. Inspect errors, empty and truncated output despite a success flag. More frames alone do not justify +1.
For ReturnAnswer give +1 for sufficient evidence, 0 if sufficiency is unclear, -1 for a known gap or absent answer. Accept numeric, textual and option answers as appropriate. Do not judge legality, rank, edit or execute candidates. Score each ID once; ties are allowed. Return only the specified JSON with candidate_id, score and one short English sentence as reason."""


CONSISTENCY_PROMPT = """Judge execution validity and confirmable conflicts with actual history. History contains executed calls and feedback, not planner reasoning. Candidates have not run. A legal repeat scores +1 even if it adds little evidence.
-1 for a specific interface or argument error, an absent input, or a clear conflict with reliable history. +1 for valid arguments and established prerequisites without a known conflict. Score 0 only for a specific unknown prerequisite. A future observation is not a prerequisite.
InputImages[i] indexes the sampled list; frame_index denotes the original frame. Use fps for seconds. Check bounds, units, variable origins and result types. Reject unexecuted or rolled-back variables. Restricted Python references, slices and supported single-level result methods are allowed. Verify the contracts of masks, reconstructions, frame lists and scalars separately. A successful wrapper can contain empty, failed, truncated or rolled-back results. For finish_reason=length inspect the actual completeness of the call.
For ReturnAnswer give +1 for a valid answer with explicit consistent support, 0 for valid submission with uncertain support and -1 for an absent, malformed or clearly contradicted answer. Numeric and textual questions do not require letters. Do not judge gain, penalize exploration, rank, edit or execute candidates. Score each ID once; ties are allowed. Return only the specified JSON with candidate_id, score and one short English sentence as reason."""


CONTRACT = """SpatialClaw uses StructuredToolCall. Each candidate contains one {"tool": name, "args": {...}}.
Modules include tools.Reconstruct, tools.SAM3, tools.Time, tools.Mask, tools.Geometry, tools.Graph and tools.Draw. Other actions include vlm.locate, vlm.ask_with_thinking, show and ReturnAnswer.
Calls are translated to Python and run in a persistent kernel. Ordinary results are stored in result_<step>. show displays images. ReturnAnswer submits an answer. InputImages/result_N/Metadata in arguments are restricted Python references; ordinary question text is literal.
show accepts image, images or visual_input with supported single images and image lists. num_images counts sampled frames; total_frames counts original frames. The evaluator sees text and image provenance, not the actual pixels. Relevant interface documentation follows:
"""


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


def english_reason(text):
    return bool(re.search(r"[A-Za-z]", text)) and not any(ch.isalpha() and not ch.isascii() for ch in text)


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
        if not isinstance(row['reason'], str) or not english_reason(row['reason']):
            raise ValueError('Evaluator must supply a specific English reason')
        scores[row['candidate_id']] = row
    if set(scores) != set(ids):
        raise ValueError('Missing evaluator candidate')
    return scores
