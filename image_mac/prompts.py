"""Image-adapted Spatial rubrics and wire contracts."""
N = """Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show."""

G = """Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis."""

V3_FORMAT = """Return a JSON object with score (-1, 0, or +1) and reason for this one candidate. Give the decisive reason in one complete English sentence ending with a period. Aim for 6-12 words and use at most 18 words and 140 characters. Omit lists and line breaks."""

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
             "Check the arguments, available image IDs, and previous calls before selecting another action."),
        0: ("An execution prerequisite remains uncertain.",
            "Verify the required image or argument before relying on this call."),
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

S = """Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations."""

S_BASIC = S + """
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence."""

ACTION = """Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters."""
LIST4 = """Propose four distinct alternative actions for the SAME current image and history. None has run. Write each alternative as one JSON object with tool and args inside its own <candidate> and </candidate> block. Use only available image IDs and observations. If the evidence supports an answer, include it as {"tool":"ReturnAnswer","args":{"answer":"<option letter>"}} in a candidate block. The Answer: line is for the executed final reply. Output only complete candidate blocks."""
DIVERSITY = """Propose one different useful next action. The following alternatives have not been executed. Return NO_ALTERNATIVE if there is no useful alternative."""
EARLY = """During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format."""
BASE = """Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation."""
REVIEW = """Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output."""
FRESH = """Answer the image question using the supplied original images. Follow the response format in the question."""

NATIVE_RECOVER = """Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations."""
