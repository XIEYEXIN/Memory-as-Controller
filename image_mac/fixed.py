"""Fixed proposal slots. Only accepted model replies can enter the pool."""
import re
from typing import NamedTuple


class Family(NamedTuple):
    tools: tuple[str, ...]
    prompt: str


FAMILIES = {
    1: Family(('localize_objects',), """Assigned family: Object localization.

Use localize_objects to locate or re-identify the target.

After an empty detection, try a different visible description only if it can still identify the requested target."""),
    2: Family(('crop', 'zoom_in', 'visualize_regions'), """Assigned family: Regional inspection.

Use crop, zoom_in, or visualize_regions to inspect a relevant region or its surrounding context.

A new drawing alone does not reveal additional visual detail."""),
    4: Family(('ocr', 'estimate_region_depth', 'estimate_object_depth', 'calculator'), """Assigned family: Reading, measurement, and computation.

Use ocr, estimate_region_depth, estimate_object_depth, or calculator.

Choose an operation that can provide a useful observation or intermediate result using existing inputs."""),
    5: Family(('get_image2images_similarity', 'get_image2texts_similarity', 'get_text2images_similarity'),
              """Assigned family: Visual and textual comparison.

Use get_image2images_similarity, get_image2texts_similarity, or get_text2images_similarity.

Specify a comparison relevant to the question through the arguments."""),
}

RESTRICTED = """Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Every function in a tool group must belong to the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer."""

FREE = """Propose one distinct next action.

Use native tool calls to check a useful unresolved detail, or submit an answer if the available evidence is sufficient.

Earlier proposals are unexecuted. Do not assume their results.

Return NO_ALTERNATIVE alone if there is no useful alternative."""


def functions(action):
    return action['args']['calls'] if action['tool'] == 'ToolGroup' else [action]


def covered(family, pool):
    return any(call['tool'] in family.tools for action in pool for call in functions(action))


def validate(family, action, text):
    if re.search(r'(?mi)^\s*Answer\s*:', text) or action['tool'] == 'ReturnAnswer':
        raise ValueError('Answer submitted in a tool-only proposal')
    for call in functions(action):
        if call['tool'] not in family.tools:
            raise ValueError(f"Unexpected {call['tool']} in a proposal limited to {', '.join(family.tools)}")
