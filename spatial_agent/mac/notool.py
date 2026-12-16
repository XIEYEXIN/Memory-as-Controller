"""Fresh key-frame QA using the same inputs as the Spatial visual fallback."""
from PIL import Image
from spatial_agent.gpu_models.image_resize import resize_for_input_images_for_backend
from spatial_agent.llm.client import LLMClient
from spatial_agent.llm.frame_mapping import grouped_key_frames, key_frame_labels
from spatial_agent.nodes.router import COT_FALLBACK_SYSTEM_PROMPT, _parse_boxed_answer


class FreshAnswerFailed(RuntimeError):
    """Exhausted the only permitted isolated request for this sample."""


async def fresh_answer(client, config, frames, instruction, session, image_labels=None):
    try:
        if not frames:
            raise ValueError("Fresh visual answer requires video frames")
        content, meta = await client.generate_vision_query(
            images=frames, question=instruction + "\n\nThink step-by-step, then place your final answer inside \\boxed{}.",
            system_prompt=COT_FALLBACK_SYSTEM_PROMPT, role_params=config.general_params,
            session_id=session, usage_session_id=session, return_metadata=True,
            image_labels=image_labels)
        if (not content or not content.strip() or meta.get('output_truncated')
                or meta.get('output_empty') or meta.get('finish_reason') not in (None, 'stop')):
            raise ValueError(f"Incomplete fresh answer: {meta.get('finish_reason')}")
    except Exception as exc:
        raise FreshAnswerFailed(f"{type(exc).__name__}: {str(exc)[:400]}") from exc
    return _parse_boxed_answer(content) or content.strip(), meta


class NoToolWorkflow:
    def __init__(self, config):
        self.config = config
        self.llm_client = LLMClient(config)

    async def arun(self, instruction, images, session_id, image_groups=None, frame_indices_groups=None, **unused):
        frames = []
        multi = image_groups is not None and len(image_groups) > 1
        groups = image_groups if multi else [images]
        selected = list(grouped_key_frames(groups, frame_indices_groups if multi else None,
                                           self.config.num_key_frames))
        for video, pos, _ in selected:
            with Image.open(groups[video - 1][pos]) as image:
                frames.append(resize_for_input_images_for_backend(
                    image.convert('RGB'), self.config.image_max_long_edge, self.config.reconstruct_backend))
        labels = None
        if multi and selected:
            videos, positions, originals = zip(*selected)
            labels = key_frame_labels(originals, positions, videos)
        answer, meta = await fresh_answer(self.llm_client, self.config, frames, instruction, session_id, labels)
        return dict(final_answer={'text': answer}, termination_reason='completed', step_count=0,
                    usage=self.llm_client.pop_session_usage(session_id))
