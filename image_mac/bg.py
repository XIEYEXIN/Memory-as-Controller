"""Belief-Gated MaC. Proposal lanes, tool ranking and stopping are separate decisions."""
import math

from . import belief, joint_n, ordered, program_g, prompts, stop
from .wire import canonical

# Ordinal priorities, not estimates of the probability of answering correctly.
WEIGHT = (0., .20, .60, 1.)
THRESHOLD = .15
FIRST_FLOOR = 1/3
REVIEW_AT = 1/3
BETA = 1.
PROFILE = dict(level_weights=list(WEIGHT),threshold=THRESHOLD,first_floor=FIRST_FLOOR,
               review_at=REVIEW_AT,beta=BETA,option_temperature=1,max_extra_checks=1)

FIRST = 'Propose the most useful tool action for this image question. Focus on a visual fact that is still unresolved.'
ALTERNATIVE = """Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient."""
LANES = (*prompts.LANES[:2],
         'Check whether a specific fact needed for the answer still needs verification. If so, propose a tool that can verify it.',
         *prompts.LANES[3:])
FORM = ordered.OUTPUT.split('\n\n2. Give the final answer')[0].replace(
    'Choose one response for this turn.',
    'Propose exactly one tool call. Do not submit an answer.') + """

2. Decline this approach
If no useful tool check is available for this approach, output only:
NO_ALTERNATIVE"""

VISUAL = prompts.VISUAL_ACCESS

N = """Evaluate the expected new evidence from each proposed tool action for the image question.
Compare the current views and observations with what this particular input and operation can reveal. Identify one unresolved fact and explain how the proposed action could help. Relevance alone is insufficient.
""" + VISUAL + """

Score each unexecuted candidate against the same history. Do not assume another candidate runs. Ties are allowed. Apply the first matching rule.
0 = The check is unrelated, already resolved, purely decorative, or unusable before submission. Repeating the same observation without a new source or method adds nothing.
3 = The action can directly verify an unresolved fact that could change the answer. The target and input are suitable, such as reading still unclear text in a well-framed crop.
2 = The action supplies a necessary intermediate observation for a specific feasible next check. For example, locating a hard-to-find target enables a later detail crop. The action need not solve the whole question.
1 = A relevant recheck whose additional value is uncertain, such as a slightly different crop with no clear missing area. A tool name matching the question alone does not justify level 2 or 3.

Allow for later use of the result and reserve one step to submit the answer. Do not treat a requested label or similarity score as proof of the target's identity.
Return one JSON object with a reviews array. Include every candidate_id exactly once, unchanged. Each item must contain candidate_id, level, evaluation and suggestion.
In evaluation name the unresolved fact and likely gain, or explain why none remains. In suggestion give one actionable next step. Use one concise English sentence per field ending with a period, at most 18 words and 140 characters. Never claim a proposed result has occurred."""

S = stop.RUBRIC


def lane(step,i,calls):
    parts = [f'Action round {step+1}.']
    if i:
        parts.extend(['## Alternative candidate',ALTERNATIVE,LANES[i-1],
                      'Unexecuted candidates for this turn:\n'+canonical(calls)])
    else:
        parts.extend(['## First candidate',FIRST])
    return '\n\n'.join([*parts,FORM])


def uncertainty(q):
    return min(1.,max(0.,(1.-max(q.values()))/(1.-1./len(q))))


def priority(level,u,step):
    # Keep exact ties (e.g. 0.2 * 0.75) out of the strict greater-than gate.
    return round(WEIGHT[level]*(max(u,FIRST_FLOOR) if step==0 else u),12)


async def decide(sel,context,base_context,schemas,records,step,remaining,calls,texts,errors):
    q = await belief.read(sel.wire,context,sel.letters)
    answer = dict(tool='ReturnAnswer',args=dict(answer=max(q,key=q.get)))
    u = uncertainty(q)
    view = records
    reviews = await joint_n.review(sel,list(enumerate(calls)),view,step,remaining,'normal',rubric=N)
    rows = [reviews[i] for i in range(len(calls))]
    levels = [row['level'] if row is not None else None for row in rows]
    values = [priority(level,u,step) if level is not None else None for level in levels]
    eligible = [i for i,v in enumerate(values) if v is not None and v>THRESHOLD]
    scores,base = [None]*len(calls),[None]*len(calls)
    winner = None
    if eligible:
        logits = await sel.wire.logits(base_context,[calls[i] for i in eligible]) if len(eligible)>1 else [0.]
        for i,z in zip(eligible,logits):
            base[i] = z
            scores[i] = z+BETA*math.log(WEIGHT[levels[i]])
        winner = max(eligible,key=scores.__getitem__)
    # The v3-joint-n signed score is not used by this policy or passed to its Planner.
    grades = [dict(evidence=None if row is None else {k:v for k,v in row.items() if k!='score'})
              for row in rows]
    sel.wire.emit('pool',decision='belief_gate',step=step,calls=calls,checks=errors,base=base,
                  grades=grades,combined=scores,initial=winner,recovery=None,uncertainty=u,
                  priorities=values,eligible=eligible)
    if winner is not None:
        sel.selected_text = texts[winner]
        return calls[winner],grades[winner]
    # One pre-submission check including on the first decision, even if confidence is high.
    check = (remaining>=2 and not sel.checked_gap and
             (step==0 or u>=REVIEW_AT-1e-12 or None in levels))
    if check:
        review = await stop.review(sel,answer,schemas,view,step,remaining,0,rubric=S)
        sel.wire.emit('pre_submission',step=step,answer=answer,review=review)
        gap = review['gap']
        if gap and gap['check']:
            sel.checked_gap = True
            action = await stop.propose_tool(sel,context,schemas,step,gap)
            if action is not None:
                try:
                    program_g.validate(action,records,schemas)
                except ValueError as exc:
                    sel.wire.emit('gap_tool',accepted=False,error=str(exc)[:300],call=action)
                else:
                    sel.wire.emit('gap_tool',accepted=True,call=action,rescored=False)
                    return action,None
    sel.wire.emit('submit',step=step,checked=check,answer=answer)
    return answer,None
