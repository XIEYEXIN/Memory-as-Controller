"""Task-specific instructions for different question types."""


def get_task_instruction(task_type: str, special_answer_token: str = "\nAnswer:") -> str:
    """Get instruction text for a specific task type.

    Args:
        task_type: Type of task (multi-choice, open-ended, etc.)
        special_answer_token: Token to mark final answer (default: "\nAnswer:")

    Returns:
        Instruction text, or empty string if task type not found
    """
    instructions = {
        "multi-choice": f"Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: {special_answer_token} [single capital letter]\n\nDo not include any text after the answer.",
    }
    return instructions.get(task_type, "")
