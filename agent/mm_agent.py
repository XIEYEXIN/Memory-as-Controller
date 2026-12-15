"""Multimodal Agent for handling text, image, and video inputs.

This agent extends BasicAgent to work with vision-language models,
supporting multimodal inputs (images, videos, or mixed) and tool calling.
"""

import os
import logging
import json
from typing import List, Dict, Optional, Union, Any

from agent.base_agent import BasicAgent
from api import APIPool, load_api_keys

logger = logging.getLogger(__name__)


class MultimodalAgent(BasicAgent):
    """Agent that can process multimodal inputs (text, images, videos) and use tools.

    Supports vision-language models via OpenAI-compatible API.
    Uses ReAct pattern for tool calling with multimodal context.
    """
    
    def __init__(
            self,
            name: str = "MultimodalAgent",
            description: str = "A multimodal agent that can process text, images, and videos",
            tool_bank: Optional[List[Union[str, Dict]]] = None,
            model_name: str = "qwen3-vl-32b-instruct",
            api_keys: Optional[List[str]] = None,
            max_iterations: Optional[int] = None,
            system_template_dir: str = "./template",
            prompt_template_file: str = "prompt_en.jinja2",
            max_concurrent_per_key: Optional[int] = None,
            base_url: Optional[str] = None,
            max_retries: Optional[int] = None,
            temperature: Optional[float] = None,
            max_tokens: Optional[int] = None,
            memory_dir: Optional[str] = None,
            preload_devices: Optional[List[str]] = None,
            config: Optional[Any] = None,
            retrieval: Optional[Dict] = None,
    ):
        """Initialize the multimodal agent.

        Args:
            name: Agent name
            description: Agent description
            tool_bank: List of tools (str names or dict configs)
            model_name: Name of the vision-language model to use
            api_keys: Optional list of API keys (auto-loaded from env if not provided)
            max_iterations: Maximum ReAct iterations (uses config default if None)
            system_template_dir: Directory for Jinja2 templates
            prompt_template_file: System prompt template file
            max_concurrent_per_key: Maximum concurrent requests per API key (uses config default if None)
            base_url: Base URL for API endpoint (uses config default if None)
            max_retries: Maximum retry attempts for failed API requests (uses config default if None)
            temperature: Sampling temperature (uses config default if None)
            max_tokens: Maximum tokens in response (uses config default if None)
            memory_dir: Directory for memory storage (uses config default if None)
            preload_devices: Devices for preloading models (inherited from base_agent)
            config: Optional Config object for default values (auto-loads if None)
            retrieval: Optional retrieval config dict (overrides config.retrieval)
        """
        if config is None:
            from config import Config
            config = Config.default()

        if retrieval:
            from config import RetrievalConfig
            config.retrieval = RetrievalConfig(**retrieval)

        self.config = config
        if max_iterations is None:
            max_iterations = config.agent.max_iterations
        if temperature is None:
            temperature = config.agent.temperature
        if max_tokens is None:
            max_tokens = config.agent.max_tokens
        if memory_dir is None:
            memory_dir = config.agent.memory_dir
        if max_concurrent_per_key is None:
            max_concurrent_per_key = config.api.max_concurrent_per_key
        if base_url is None:
            base_url = config.api.base_url
        if max_retries is None:
            max_retries = config.api.max_retries
        
        super().__init__(
            name=name,
            description=description,
            tool_bank=tool_bank,
            system_template_dir=system_template_dir,
            preload_devices=preload_devices,
        )

        self.model_name = model_name.lower()
        self.max_iterations = max_iterations
        self.prompt_template_file = prompt_template_file
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.memory_dir = memory_dir

        if api_keys is None:
            try:
                api_keys = load_api_keys()
            except Exception as e:
                raise ValueError(
                    f"Failed to load API keys: {str(e)}. "
                    "Please provide api_keys or ensure LLM_API_KEY is set in .env file."
                )

        self.api_pool = APIPool(
            model_name=model_name,
            api_keys=api_keys,
            max_concurrent_per_key=max_concurrent_per_key,
            base_url=base_url,
            max_retries=max_retries,
            parse_json=False,
        )

        self.search_experiences_tool = None
        if config.retrieval.enable:
            self._init_state_retrieval(config.retrieval)

    def _init_state_retrieval(self, rc) -> None:
        """Initialize state-level retrieval (search_experiences tool)."""
        from mm_memory.embedder import Embedder
        from mm_memory.state_bank import StateBank
        from tool.search_experiences_tool import SearchExperiencesTool

        embedder = Embedder(
            model_name=rc.embedding_model,
            base_url=rc.embedding_base_url,
            api_key=rc.embedding_api_key or "dummy",
        )

        state_bank = StateBank(
            rc.bank_memory_dir,
            bank_dir_name=rc.bank_dir_name or "state_bank",
        )
        self.search_experiences_tool = SearchExperiencesTool(
            state_bank=state_bank,
            embedder=embedder,
            retrieval_config=rc,
        )
        self.tool_bank["search_experiences"] = self.search_experiences_tool
        logger.info(f"State retrieval initialized: bank={rc.bank_memory_dir}, embedding={rc.embedding_model}")
    
    async def close(self) -> None:
        """Release resources held by sub-components. Call after all tasks are done."""
        pass
    
    def _build_system_prompt(self) -> str:
        """Build system prompt using Jinja2 template.

        Returns:
            System prompt string
        """
        if not self.tool_bank:
            return "You are a multimodal assistant that can understand text, images, and videos. Analyze the question carefully and provide clear answers."

        template = self.jinja_env.get_template(self.prompt_template_file)
        system_prompt = template.render(
            has_state_retrieval=bool(self.search_experiences_tool),
        )

        return system_prompt
    
    
    async def _call_llm(
            self,
            system_prompt: str,
            conversation_history: List[Dict[str, Any]],
            tools: Optional[List[Dict]] = None,
            tool_choice: Optional[Union[str, Dict]] = None,
    ) -> Dict[str, Any]:
        """Call the LLM using the API pool.
        
        Args:
            system_prompt: System prompt string
            conversation_history: List of messages in OpenAI format with roles (user/assistant/tool)
            tools: Optional list of tool definitions
            tool_choice: Override tool_choice (defaults to "auto"/"none")
            
        Returns:
            Dict with answer, tool_calls (if any), and other metadata
        """
        if tool_choice is None:
            tool_choice = "auto" if tools else "none"
        result = await self.api_pool.execute(
            "qa",
            system=system_prompt,
            messages=conversation_history,
            tools=tools,
            tool_choice=tool_choice,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        
        return result
    
    async def act(
            self,
            query: str,
            images: Optional[List[Union[str, Dict]]] = None,
            videos: Optional[List[Union[str, Dict]]] = None,
            verbose: bool = True,
            return_history: bool = False,
            task_metadata: Optional[Dict] = None,
    ) -> Union[str, Dict]:
        """Execute a multimodal query with tool support using ReAct pattern.
        
        Args:
            query: Text query
            images: Optional list of image paths/URLs or dicts with image params
            videos: Optional list of video paths/URLs or dicts with video params
            verbose: Whether to print execution steps
            return_history: Whether to return full execution history
            task_metadata: Optional metadata for memory trace (dataset_id, dataset, sub_task, type, etc.)
            
        Returns:
            Final response string, or dict with response and history if return_history=True
        """
        if verbose:
            logger.info(f"\n{'='*80}")
            logger.info(f"📝 USER QUERY")
            logger.info(f"{'='*80}")
            logger.info(f"Query: {query}")
            if images:
                logger.info(f"Images: {len(images)} image(s)")
            if videos:
                logger.info(f"Videos: {len(videos)} video(s)")
            logger.info(f"{'='*80}\n")

        from mm_memory import Memory
        memory = Memory(base_dir=self.memory_dir)

        dataset_id = None
        metadata_kwargs = {}
        if task_metadata:
            dataset_id = task_metadata.get("dataset_id")
            for key, value in task_metadata.items():
                if key != "dataset_id":
                    metadata_kwargs[key] = value
        
        task_id = memory.start_task(query, dataset_id=dataset_id, **metadata_kwargs)
        
        if verbose:
            logger.info(f"💾 Memory initialized: Task ID = {task_id}\n")

        if images:
            for img in images:
                img_path = img if isinstance(img, str) else img.get("image")
                if img_path and os.path.exists(img_path):
                    memory.add_input(img_path, "img")
        
        if videos:
            for vid in videos:
                vid_path = vid if isinstance(vid, str) else vid.get("video")
                if vid_path and os.path.exists(vid_path):
                    memory.add_input(vid_path, "vid")

        system_prompt = self._build_system_prompt()
        tools_schema = self._build_tools_schema() if self.tool_bank else None

        if memory:
            available_refs = []
            if images:
                for idx in range(len(memory.trace_data["input"].get("images", []))):
                    available_refs.append(memory.trace_data["input"]["images"][idx]["id"])
            
            if available_refs:
                refs_text = ", ".join(available_refs)
                query_with_refs = f"Available images: {refs_text}\n\n{query}"
            else:
                query_with_refs = query
        else:
            query_with_refs = query

        initial_user_content = [{"type": "text", "text": query_with_refs}]

        if images:
            for img in images:
                if isinstance(img, str):
                    initial_user_content.append({"type": "image", "image": img, "initial": True})
                elif isinstance(img, dict):
                    initial_user_content.append({"type": "image", "initial": True, **img})

        if videos:
            for vid in videos:
                if isinstance(vid, str):
                    initial_user_content.append({"type": "video", "video": vid, "initial": True})
                elif isinstance(vid, dict):
                    initial_user_content.append({"type": "video", "initial": True, **vid})

        conversation_history = [
            {"role": "user", "content": initial_user_content}
        ]

        history = []
        current_trajectory = []
        state_experience: Optional[str] = None
        pending_retrieval_logs: List[Dict[str, Any]] = []
        retrieval_state_index = -1
        force_search = False

        action_turns = 0
        total_turns = 0
        max_epoch = int(getattr(self.config.retrieval, "max_epoch", 1))
        max_total_turns = self.max_iterations + max(1, max_epoch) * max(1, self.max_iterations)

        def _flush_pending_retrieval_logs() -> None:
            if memory and pending_retrieval_logs:
                next_step = memory._next_step()
                memory.log_state_retrieval(next_step=next_step, rounds=list(pending_retrieval_logs))
                pending_retrieval_logs.clear()

        while action_turns < self.max_iterations and total_turns < max_total_turns:
            total_turns += 1

            if self.search_experiences_tool and memory:
                state_index = len(current_trajectory)
                if state_index != retrieval_state_index:
                    from mm_memory.state_bank import StateBank

                    state_elements = StateBank.state_to_elements(
                        memory.trace_data,
                        current_trajectory,
                        state_index,
                    )
                    self.search_experiences_tool.reset_state(state_elements)
                    retrieval_state_index = state_index
                    force_search = True

            if verbose:
                logger.info(f"\n{'─'*80}")
                logger.info(f"🔄 ITERATION {total_turns}")
                logger.info(f"{'─'*80}")

            try:
                if verbose:
                    logger.info(f"\n📥 INPUT TO LLM:")
                    logger.info(f"   Conversation history: {len(conversation_history)} message(s)")
                    for idx, msg in enumerate(conversation_history, 1):
                        role = msg.get("role", "unknown")
                        content = msg.get("content", "")
                        if isinstance(content, list):
                            logger.info(f"   [{idx}] role={role}, content items: {len(content)}")
                        elif isinstance(content, str):
                            logger.info(f"   [{idx}] role={role}, text: {content[:80]}...")
                        else:
                            logger.info(f"   [{idx}] role={role}")
                
                tc = None
                if force_search and self.search_experiences_tool and tools_schema:
                    tc = {"type": "function", "function": {"name": "search_experiences"}}
                response = await self._call_llm(system_prompt, conversation_history, tools_schema, tool_choice=tc)
                
                if verbose:
                    logger.info(f"\n📤 LLM RESPONSE:")
                    logger.info(f"Answer: {response.get('answer', '')[:200]}...")
                    if response.get('tool_calls'):
                        logger.info(f"Tool calls: {len(response['tool_calls'])} tool(s)")
                    
            except Exception as e:
                error_msg = f"Error calling LLM: {str(e)}"
                logger.error(error_msg)
                import traceback
                traceback.print_exc()
                if return_history:
                    return {
                        "response": error_msg,
                        "history": history,
                        "success": False,
                    }
                return error_msg

            if response.get("retry_feedback"):
                # No tool ID or observation exists for an incomplete model response.
                feedback = response["retry_feedback"]
                conversation_history.append({"role": "user", "content": feedback})
                history.append({"iteration": total_turns, "failed_action": feedback})
                action_turns += 1
                continue

            tool_calls = response.get("tool_calls", [])

            if tool_calls:
                assistant_content = response.get("answer", "") or ""
                all_search_calls = all(
                    tc.get("function", {}).get("name") == "search_experiences"
                    for tc in tool_calls
                )

                if memory and assistant_content and not all_search_calls:
                    _flush_pending_retrieval_logs()
                    memory.log_think(assistant_content)

                assistant_message = {
                    "role": "assistant",
                    "content": assistant_content,
                    "tool_calls": tool_calls
                }
                conversation_history.append(assistant_message)

                for tool_call in tool_calls:
                    tool_id = tool_call["id"]
                    tool_name = tool_call["function"]["name"]
                    tool_args = tool_call["function"]["arguments"]

                    if tool_name == "search_experiences" and self.search_experiences_tool:
                        tool_args_dict = json.loads(tool_args) if isinstance(tool_args, str) else tool_args
                        obs_text, log_entry = await self.search_experiences_tool.call_async(tool_args_dict)
                        conversation_history.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": obs_text,
                        })
                        state_experience = obs_text
                        pending_retrieval_logs.append(log_entry)
                        force_search = False
                        if verbose:
                            logger.info(f"\n🔧 TOOL EXECUTION: {tool_name}")
                            logger.info(f"   Input: {tool_args}")
                            logger.info(f"   Output: {obs_text}")
                        history.append({
                            "iteration": total_turns,
                            "action": tool_name,
                            "action_input": tool_args,
                            "observation": obs_text,
                        })
                        continue

                    original_properties = None
                    resolved_args_str = tool_args
                    if memory:
                        try:
                            tool_args_dict = json.loads(tool_args) if isinstance(tool_args, str) else tool_args
                            if isinstance(tool_args_dict, dict):
                                original_properties = tool_args_dict.copy()
                                resolved_args = memory.resolve_ids(tool_args_dict)
                                resolved_args_str = json.dumps(resolved_args)
                        except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as e:
                            logger.debug(f"Failed to resolve IDs in tool args: {e}")

                    tool_result = self._call_tool(tool_name, resolved_args_str)
                    _flush_pending_retrieval_logs()

                    traj_observation = None

                    if isinstance(tool_result, dict):
                        output_image = tool_result.get("output_image")
                        output_video = tool_result.get("output_video")

                        if output_image:
                            output_object = output_image
                            output_type = "img"
                        elif output_video:
                            output_object = output_video
                            output_type = "vid"
                        else:
                            output_object = None
                            output_type = None

                        observation_data = {k: v for k, v in tool_result.items()
                                           if k not in ["output_image", "output_video"]}

                        if output_object:
                            observation = None
                        else:
                            if memory:
                                observation_data = memory.resolve_paths_to_ids(observation_data)
                            observation = self._format_observation(observation_data, tool_name)

                    elif isinstance(tool_result, str):
                        observation = tool_result
                        output_object = None
                        output_type = None
                        observation_data = None
                    else:
                        from PIL import Image
                        if isinstance(tool_result, Image.Image):
                            output_object = tool_result
                            output_type = "img"
                            observation_data = {}
                            observation = None
                        else:
                            observation = str(tool_result)
                            output_object = None
                            output_type = None
                            observation_data = None

                    if output_object and output_type:
                        observation_text = None
                        image_path = None
                        user_description = None

                        if memory:
                            try:
                                properties = original_properties if original_properties is not None else (
                                    json.loads(tool_args) if isinstance(tool_args, str) else tool_args
                                )

                                from tool.base_tool import TOOL_REGISTRY
                                tool_instance = TOOL_REGISTRY.get(tool_name)
                                if tool_instance:
                                    description = tool_instance().generate_description(
                                        properties,
                                        observation_data if isinstance(observation_data, dict) else {}
                                    )
                                else:
                                    description = f"{tool_name} output"

                                output_id = memory.log_action(
                                    tool=tool_name,
                                    properties=properties,
                                    observation=observation_data or {},
                                    output_object=output_object,
                                    output_type=output_type,
                                    description=description,
                                    state_experience=state_experience,
                                )

                                if output_id:
                                    obs_parts = [f"Generated {output_id}: {description}"]

                                    if observation_data:
                                        formatted_data = self._format_observation(observation_data, tool_name)
                                        obs_parts.append(formatted_data)

                                    observation_text = ". ".join(obs_parts) if len(obs_parts) > 1 else obs_parts[0]
                                    user_description = f"{output_id}: {description}"
                                else:
                                    observation_text = "Output Saved"

                                if output_type == "img":
                                    image_path = memory.get_file_path(output_id)

                                observation = observation_text
                                traj_observation = description
                            except Exception as e:
                                if verbose:
                                    logger.warning(f"Failed to log action to memory: {e}")
                                observation_text = self._format_observation(observation_data, tool_name) if observation_data else "Output generated"
                                observation = observation_text
                        else:
                            observation_text = self._format_observation(observation_data, tool_name) if observation_data else "Output generated"
                            observation = observation_text

                            if output_type == "img":
                                from PIL import Image
                                import tempfile

                                if isinstance(output_object, Image.Image):
                                    os.makedirs("temp_images", exist_ok=True)
                                    temp_file = tempfile.NamedTemporaryFile(
                                        delete=False,
                                        suffix=".png",
                                        dir="temp_images"
                                    )
                                    output_object.save(temp_file.name)
                                    image_path = temp_file.name
                                else:
                                    image_path = output_object

                        conversation_history.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": observation_text
                        })

                        if image_path and output_type == "img":
                            user_content = []
                            if user_description:
                                user_content.append({"type": "text", "text": user_description})
                            user_content.append({"type": "image", "image": image_path})

                            conversation_history.append({
                                "role": "user",
                                "content": user_content
                            })

                    elif memory:
                        try:
                            properties = original_properties if original_properties is not None else (
                                json.loads(tool_args) if isinstance(tool_args, str) else tool_args
                            )
                            memory.log_action(
                                tool=tool_name,
                                properties=properties,
                                observation=observation,
                                state_experience=state_experience,
                            )
                        except Exception as e:
                            if verbose:
                                logger.warning(f"Failed to log action to memory: {e}")

                        conversation_history.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": observation
                        })
                    else:
                        conversation_history.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": observation
                        })

                    if verbose:
                        logger.info(f"\n🔧 TOOL EXECUTION: {tool_name}")
                        logger.info(f"   Input: {tool_args}")
                        logger.info(f"   Output: {observation}")

                    history.append({
                        "iteration": total_turns,
                        "action": tool_name,
                        "action_input": tool_args,
                        "observation": observation,
                    })

                    current_trajectory.append({
                        "state_index": len(current_trajectory),
                        "action": {
                            "thinking": assistant_content or "",
                            "tool": tool_name,
                            "parameters": original_properties or {},
                            "observation": traj_observation if traj_observation is not None else (observation or ""),
                        }
                    })
                    action_turns += 1

            else:
                final_answer = response.get("answer", "")
                _flush_pending_retrieval_logs()
                
                if memory:
                    memory.log_answer(final_answer, state_experience=state_experience)
                    memory.end_task(success=True)
                    if verbose:
                        logger.info(f"💾 Saved trace to: {memory.task_dir}/trace.json")


                
                history.append({
                    "iteration": total_turns,
                    "final_response": final_answer,
                })

                if verbose:
                    logger.info(f"\n{'='*80}")
                    logger.info("✅ TASK COMPLETED!")
                    logger.info(f"{'='*80}")
                
                result = {
                    "response": final_answer,
                    "history": history,
                    "success": True,
                }
                if task_id:
                    result["task_id"] = task_id
                
                if return_history:
                    return result
                return final_answer
        
        if total_turns >= max_total_turns:
            final_msg = "Safety stop reached before completion."
        else:
            final_msg = "Maximum action iterations reached without completing the task."
        logger.warning(final_msg)
        _flush_pending_retrieval_logs()
        
        if memory:
            memory.end_task(success=False)
            if verbose:
                logger.info(f"💾 Saved incomplete trace to: {memory.task_dir}/trace.json")


        
        result = {
            "response": final_msg,
            "history": history,
            "success": False,
        }
        if task_id:
            result["task_id"] = task_id
        
        if return_history:
            return result
        return final_msg

