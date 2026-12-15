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

S = """Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations."""

S_BASIC = S + """
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence."""

ACTION = """Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters."""
DIVERSITY = """Propose one different useful next action. The following alternatives have not been executed. Return NO_ALTERNATIVE if there is no useful alternative."""
EARLY = """During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format."""
BASE = """Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation."""
REVIEW = """Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output."""
FRESH = """Answer the image question using the supplied original images. Follow the response format in the question."""

NATIVE_RECOVER = """Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations."""

LANES = (
    "Find an executable check that could correct a mistaken target or reveal a missing observation.",
    "Try a different source region, measurement, or reading operation that would resolve a different uncertainty.",
    "Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.",
    "Try an independent way to check the most consequential visual claim.",
    "Use the feedback to propose a useful route still absent from the pool.",
)
ALTERNATIVES = """Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative."""

VISUAL_ACCESS = """The information array contains every successful tool call and its actual feedback in execution order. Attachment numbers start at 1 and refer to the returned images in this request, in order. Inspect those images together with their source calls and text. The original question images are visible to the Planner but are not separately attached here. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence."""

N_VISUAL = N + '\n' + VISUAL_ACCESS
S_VISUAL = S + '\n' + VISUAL_ACCESS + """
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence."""
G_STATUS = G + """
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Tool result text and pixels are withheld. Their absence is not an execution failure."""
