"""API key loader from environment file."""

import os
from typing import List
from dotenv import load_dotenv


def load_api_keys(env_path: str = ".env") -> List[str]:
    """
    Load LLM API keys from environment file.

    Reads LLM_API_KEY from the environment file and returns as a list.
    If the file doesn't exist, attempts to read from environment variables.

    Args:
        env_path: Path to .env file (default: .env)

    Returns:
        List containing the API key string

    Raises:
        ValueError: If no API key is found

    Example:
        # In your .env file:
        LLM_API_KEY=your-api-key-here

        # In your code:
        keys = load_api_keys()
        # Returns: ["your-api-key-here"]
    """
    # Try to load from file if it exists
    if os.path.exists(env_path):
        load_dotenv(env_path)

    # Get API key from environment
    api_key = os.environ.get("LLM_API_KEY", "").strip()

    if not api_key:
        raise ValueError(
            "LLM_API_KEY not found. "
            "Please set it in your .env file or environment variables."
        )

    return [api_key]
