"""Fresh key-frame QA using the same inputs as the Spatial visual fallback."""
from PIL import Image
from spatial_agent.gpu_models.image_resize import resize_for_input_images_for_backend
from spatial_agent.llm.client import LLMClient
from spatial_agent.llm.frame_mapping import select_key_frame_indices
from spatial_agent.nodes.router import COT_FALLBACK_SYSTEM_PROMPT, _parse_boxed_answer


async def fresh_answer(client, config, frames, instruction, session):
    if not frames:
        raise ValueError("Fresh visual answer requires video frames")
    content, meta = await client.generate_vision_query(
        images=frames, question=instruction + "\n\nThink step-by-step, then place your final answer inside \\boxed{}.",
        system_prompt=COT_FALLBACK_SYSTEM_PROMPT, role_params=config.general_params,
        session_id=session, usage_session_id=session, return_metadata=True)
    return _parse_boxed_answer(content) or content.strip(), meta


class NoToolWorkflow:
    def __init__(self, config):
        self.config = config
        self.llm_client = LLMClient(config)

    async def arun(self, instruction, images, session_id, **unused):
        frames = []
        for i in select_key_frame_indices(len(images), self.config.num_key_frames):
            with Image.open(images[i]) as image:
                frames.append(resize_for_input_images_for_backend(
                    image.convert('RGB'), self.config.image_max_long_edge, self.config.reconstruct_backend))
        answer, meta = await fresh_answer(self.llm_client, self.config, frames, instruction, session_id)
        return dict(final_answer={'text': answer}, termination_reason='completed', step_count=0,
                    usage=self.llm_client.pop_session_usage(session_id))
