"""llm_step_node: calls the LLM, validates structured response, extracts code.

The first user message may contain key frame images (sighted mode).
Subsequent tool feedback can also contain inline images from show.
"""

import asyncio
import json
import httpx
import logging
import re
from typing import Any, Dict

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from spatial_agent.llm.react_response_schema import ReactResponseValidator, validate_action
from spatial_agent.llm.react_prompt import action_format
from spatial_agent.llm.response_schema import LLMResponseValidator
from spatial_agent.state import AgentState

_logger = logging.getLogger(__name__)


async def llm_step_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    """Call the LLM and validate the structured response.

    On validation failure: increments ``failure_count``, appends an error
    message, and sets ``current_llm_response = None`` so ``execute_node``
    skips execution.
    """
    cfg = config["configurable"]
    llm_client = cfg["llm_client"]
    logger = cfg.get("logger")

    # Preserve the text and multimodal parts of the live conversation.
    messages = _state_messages_to_openai(state["messages"])

    cfg.get("termination_guard", {})["steps"]=state["step_count"]+1
    review = None
    invalid = None
    try:
        agent_config = cfg["agent_config"]
        if agent_config.controller_mode == "memory_controller" and agent_config.spatial_protocol == "v3-lanes":
            from spatial_agent.mac.lanes import choose
            from spatial_agent.mac.lanes import InvalidRecovery
            try:
                raw_text, review = await choose(state, config, messages)
            except InvalidRecovery as exc:
                raw_text, review, invalid = "", None, str(exc)
            reasoning = None
        elif agent_config.controller_mode == "memory_controller" and agent_config.spatial_protocol == "v3":
            from spatial_agent.mac.v3_controller import choose
            raw_text, review, invalid = await choose(state, config, messages)
            reasoning = None
        elif agent_config.controller_mode == "memory_controller":
            from spatial_agent.mac.controller import propose_and_select
            raw_text, reasoning = await propose_and_select(state, config, messages)
        elif agent_config.executor_type == "react":
            if agent_config.spatial_protocol == "v3-lanes":
                messages = [*messages, dict(role="user", content=action_format())]
            raw_text, reasoning, meta = await llm_client.generate(
                messages, role_params=agent_config.main_params,
                session_id=state["session_id"], usage_session_id=state["session_id"],
                return_metadata=True)
            if (meta.get("output_truncated") or meta.get("finish_reason") not in (None,"stop")
                    or (agent_config.spatial_protocol == "v3-lanes" and
                        (meta.get("finish_reason") != "stop" or not (raw_text or "").strip()))):
                invalid="Incomplete action: "+str(meta.get("finish_reason"))
        else:
            raw_text, reasoning = await llm_client.generate(
                messages, role_params=agent_config.main_params,
                session_id=state["session_id"],
                usage_session_id=state["session_id"],
            )
    except Exception as exc:
        from spatial_agent.mac.scoring import ContextBudgetError, ScoringProtocolError
        from openai import APIConnectionError, APITimeoutError, APIStatusError
        if isinstance(exc, (ContextBudgetError, ScoringProtocolError,
                            APIConnectionError, APITimeoutError, APIStatusError,
                            httpx.RequestError, httpx.HTTPStatusError)):
            if logger:
                logger.log_step(state['session_id'], dict(event_type='infrastructure_or_budget_error',
                    step_index=state['step_count'], error_type=type(exc).__name__, error=str(exc)))
            raise
        if agent_config.spatial_protocol in ("v3", "v3-lanes"):
            raise
        # LLM call failed entirely (timeout, connection error, API error)
        error_msg = f"LLM call failed: {type(exc).__name__}: {exc}"
        _logger.warning("[llm_step_node] %s (step %d)", error_msg, state["step_count"])

        if logger:
            logger.log_step(state["session_id"], {
                "event_type": "llm_call",
                "step_index": state["step_count"],
                "raw_response": "",
                "error": error_msg,
            })

        # Connection errors are transient infra issues — do NOT increment
        # failure_count (which would cause premature force-termination).
        from openai import APIConnectionError, APITimeoutError
        is_transient = isinstance(exc, (APIConnectionError, APITimeoutError,
                                        ConnectionError, OSError, asyncio.TimeoutError))

        return {
            "messages": [AIMessage(content=f"[LLM Error] {error_msg}")],
            "current_llm_response": None,
            "failure_count": state["failure_count"] if is_transient else state["failure_count"] + 1,
            "last_error_type": "llm_connection_error" if is_transient else "llm_call_failed",
        }

    # Validate structured response (code agent: markdown+code; react: markdown+JSON tool call)
    executor_type = getattr(agent_config, "executor_type", "code")
    try:
        if invalid:
            raise ValueError(invalid)
        if executor_type == "react":
            if agent_config.spatial_protocol == "v3-lanes":
                validated_call, parsed = validate_action(raw_text, state["step_count"], state["instruction"],
                                            cfg.get("option_labels"))
            else:
                parsed = ReactResponseValidator.validate(raw_text, step=state["step_count"])
        else:
            parsed = LLMResponseValidator.validate(raw_text)
    except ValueError as exc:
        error_msg = str(exc)[:500]
        # Minimal placeholder so the assistant turn is represented in context.
        # Don't echo the raw malformed output — it's noise and bloats context.
        ai_msg = AIMessage(content=f"[Format Error] {error_msg}")
        feedback_msg = HumanMessage(
            content=(
                f"Action failed: {error_msg}. No tool ran. Choose the next action in the required format."
            )
        )

        if logger:
            logger.log_step(state["session_id"], {
                "event_type": "llm_call",
                "step_index": state["step_count"],
                "raw_response": raw_text[:2000],
                "error": error_msg,
            })

        return {
            "messages": [ai_msg, feedback_msg],
            "current_llm_response": None,
            "failure_count": state["failure_count"] + 1,
            "last_error_type": "validation_failed",
            "action_errors": [*state.get("action_errors", []),
                              dict(step=state["step_count"],error=error_msg,executed=False)],
        }

    # Success: extract structured response
    response_dict = {
        "purpose": parsed.purpose,
        "reasoning": parsed.reasoning,
        "next_goal": parsed.next_goal,
        "code": parsed.code,
    }
    if executor_type == "react":
        if agent_config.spatial_protocol == "v3-lanes":
            response_dict["tool_call"] = validated_call
        else:
            clean = LLMResponseValidator._strip_thinking(raw_text) or raw_text
            envelope = ReactResponseValidator._parse_markdown_schema(clean)
            response_dict["tool_call"] = json.loads(envelope["tool_call"])

    # Code and legacy ReAct histories use the internal Python form. Current
    # structured runs keep the original Markdown + JSON instead.
    body_label = "Tool Call (translated)" if executor_type == "react" else "Code"
    ai_content = (
        f"**Purpose**: {parsed.purpose}\n"
        f"**Reasoning**: {parsed.reasoning}\n"
        f"**Next Goal**: {parsed.next_goal}\n"
        f"**{body_label}**:\n```python\n{parsed.code}\n```"
    )
    if executor_type == "react" and agent_config.structured_json_history:
        from spatial_agent.mac.format import format_response
        ai_content = format_response(response_dict)
    ai_msg = AIMessage(content=ai_content)

    if logger:
        logger.log_step(state["session_id"], {
            "event_type": "llm_call",
            "step_index": state["step_count"],
            "raw_response": raw_text[:5000],
            "parsed_response": response_dict,
            "reasoning_content": reasoning,
        })

    return {
        **({"selected_reviews": [*state.get("selected_reviews", []), review][-2:]} if review else {}),
        "messages": [ai_msg],
        "current_llm_response": response_dict,
        "failure_count": 0,  # reset on success
        "last_error_type": None,
    }


def _state_messages_to_openai(messages) -> list:
    """Convert LangGraph messages to OpenAI-format dicts."""
    result = []
    for msg in messages:
        if hasattr(msg, "type"):
            role = {"system": "system", "human": "user", "ai": "assistant"}.get(
                msg.type, "user"
            )
        else:
            role = "user"

        # Preserve images in both the initial user message and later feedback.
        if isinstance(msg.content, (str, list)):
            content = msg.content
        else:
            content = str(msg.content)
        result.append({"role": role, "content": content})
    return result
