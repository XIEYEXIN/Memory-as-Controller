"""Image-adapted Spatial rubrics and wire contracts."""
N = """Score the expected evidence gain of this tool action. Use its actual arguments and the successful observations in information. The action has not run.
+1: It can supply a missing observation or necessary input that helps distinguish answers. Locating an object, obtaining its mask, establishing scale, or connecting views can each be a useful single step.
0: An ordinary recheck, a rephrased question, or an unclear gain. Different overlapping crop coordinates do not by themselves add evidence.
-1: The target is already resolved and this repetition adds nothing relevant, the output is unrelated, or the final round cannot use the intermediate result.
A new attribute on the same image or a targeted check of an unreliable observation can earn +1. A query label, successful execution, or an object reference does not establish what the image shows. The main agent saw images; you see text and provenance."""

G = """Check the tool interface, execution prerequisites, and exact repetition against executed history. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, an argument violates the type, dimensions or index bounds, or a variable is missing or rolled back. Name the field.
-1: prior_identical_steps is nonempty. Cite a matching step. An empty list rules out an exact repeat. A different image, query, variable expression, number, or image order makes the calls distinct even with the same tool and target.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call is valid and has no exact match. Exploration, verification and preparation can all be valid. Ignore expected gain, claims about image content, and whether the call alone solves the task."""

S = """Judge only this ReturnAnswer. Do the observations already support this specific option or value over its closest alternative? Check for evidence gaps first.
-1: A number, dimension or identity written in the candidate or query is presented as a tool result. A mask area in pixels, a reconstruction reference, a scale factor or a distance between supplied constants does not measure the target's physical extent.
-1: The question specifies an origin and facing direction, but only screen coordinates or a VLM quadrant label are available and the reference axis is still unresolved.
-1: An exact total is inferred from a local lower bound, sampled sightings or overlapping views without deduplication. Repeated estimates from one source have not resolved a material discrepancy.
-1: Queries share the same images or orientation assumption and agree without grounding the requested reference frame. Co-occurrence or absence in partial crops is used to establish causality, a global conclusion about the whole image.
-1: The answer relies on a success flag, empty result, incomplete preparation, or an unexecuted calculation; or it lists several quantities without identifying the requested one.
-1: A numeric question receives only a claim that measurement is impossible after one method failed. Running out of rounds adds no evidence.
0: Text alone cannot settle sufficiency and the decisive information may be in images seen by the main agent. Do not infer absence from your lack of image access.
+1: Actual observations distinguish the closest alternative. A grounded approximation with a plausible scale and matching units can suffice, as can reliable cross-view correspondence or counts with coverage and deduplication.
Use recorded observations, queries and sources. Do not invent observations from outside knowledge."""

V3_FORMAT = """For each ID return -1, 0, or +1 and one complete English sentence giving the decisive reason. Aim for 6-12 words; use at most 18 words and 140 characters. End with a period. Do not use line breaks, lists, or a chain of reasoning. Return only the required JSON."""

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

S_BASIC = """Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations.
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence."""

ACTION = """Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters."""
LIST4 = """Propose four distinct alternative actions for the SAME current state in one reply. Write each separate JSON action inside <candidate> and </candidate>. None has run. When the evidence already supports a particular answer, include ReturnAnswer among the alternatives. Use only currently available images and observations. Write four complete blocks. Each block contains only one JSON object with tool and args. No text outside the blocks."""
DIVERSITY = """Propose one different useful next action. The following alternatives have not been executed. Return NO_ALTERNATIVE if there is no useful alternative."""
EARLY = """During the first 8 rounds, prefer gathering discriminating evidence. Use ReturnAnswer early if the available evidence already suffices."""
RECOVER = """Review the unexecuted proposals, fallible evaluations and validation errors below. Return exactly one JSON object with tool and args. Do not use the four-candidate format. ReturnAnswer is allowed. Do not invent observations."""
BASE = """Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation."""
REVIEW = """Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output."""
FRESH = """Answer the image question using the supplied original images. Follow the response format in the question."""

NATIVE_RECOVER = """Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations."""
