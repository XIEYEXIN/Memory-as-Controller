"""
Example: Vanilla Chain-of-Thought (CoT) mode
Direct LLM query without tools or memory retrieval.
"""

import asyncio
from runner import Runner


async def main():
    """Run evaluation with vanilla CoT (no tools, no memory)."""

    dataset_jsonl = "data/benchmark/example_dataset.jsonl"
    dataset_image_dir = "data/benchmark/images"

    agent_config = {
        "tool_bank": None,
        "model_name": "qwen3-vl-32b-instruct",
        "max_tokens": 40000,
        "temperature": 0.7,
        "max_iterations": 1,
        "base_url": "http://localhost:8000/v1",  # Replace with your API endpoint
        "api_keys": ["your-api-key-here"],  # Replace with your actual API keys
    }

    runner = Runner(
        jsonl_path=dataset_jsonl,
        image_dir=dataset_image_dir,
        agent_config=agent_config,
        output_dir="results/vanilla_cot",
        batch_size=100,
        max_concurrent=10,
        verbose=True
    )

    stats = await runner.run_evaluation()

    print("\n" + "="*80)
    print("📊 Evaluation Statistics")
    print("="*80)
    print(f"Overall Accuracy: {stats['accuracy']*100:.2f}%")
    print(f"Total: {stats['total']}, Correct: {stats['correct']}")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(main())
