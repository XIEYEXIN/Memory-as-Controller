"""
Example: MuSE Agent (Full system)
Multimodal State-level Experience retrieval with tools.
Combines ReAct tool use with state-level experience retrieval for enhanced performance.
"""

import asyncio
from runner import Runner


async def main():
    """Run evaluation with full MuSE Agent (tools + state-level retrieval)."""

    dataset_jsonl = "data/benchmark/example_dataset.jsonl"
    dataset_image_dir = "data/benchmark/images"

    agent_config = {
        "tool_bank": [
            "ocr",
            "solve_math_equation",
            "web_search",
            "localize_objects",
            "zoom_in",
            "calculator",
            "crop",
            "visualize_regions",
            "estimate_region_depth",
            "estimate_object_depth",
            "get_image2images_similarity",
            "get_image2texts_similarity",
            "get_text2images_similarity"
        ],
        "model_name": "qwen3-vl-32b-instruct",
        "max_tokens": 40000,
        "temperature": 0.7,
        "memory_dir": "memory/muse_agent",
        "max_iterations": 20,
        "base_url": "http://localhost:8000/v1",  # Replace with your LLM API endpoint
        "api_keys": ["your-api-key-here"],  # Replace with your actual API keys

        "retrieval": {
            "enable": True,
            "bank_memory_dir": "memory/train",
            "bank_dir_name": "state_bank",
            "embedding_model": "Qwen/Qwen3-VL-Embedding-8B",
            "embedding_base_url": "http://localhost:8001/v1",  # Replace with your embedding API endpoint
            "min_score": 0.1,  # Cosine similarity threshold
            "min_q_value": 5,  # Q-value filter
            "experience_top_n": 3,  # Number of experiences per search (Wide Search)
            "max_epoch": 3,  # Max retrieval rounds per state (Deep Search)
        },
    }

    runner = Runner(
        jsonl_path=dataset_jsonl,
        image_dir=dataset_image_dir,
        agent_config=agent_config,
        output_dir="results/muse_agent",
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
