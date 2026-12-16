"""Main entry point for benchmark evaluation.

Usage::

    python -m spatial_agent.entrypoints.run \\
        --dataset spatial_agent/config/dataset/erqa.json \\
        --model spatial_agent/config/model/qwen3.5-122b-a10b.json \\
        --concurrency 4
"""

import argparse
import asyncio
import hashlib
import json
import os
import shutil
from typing import Dict

from tqdm.asyncio import tqdm


def parse_args():
    parser = argparse.ArgumentParser(description="Spatial Agent Benchmark Evaluation")
    parser.add_argument("--model", type=str, default=None,
                        help="Path to model config JSON (config/model/<model>.json)")
    parser.add_argument("--dataset", type=str, required=True,
                        help="Path to dataset config JSON (config/dataset/<benchmark>.json). "
                             "The benchmark name is inferred from the JSON's \"benchmark\" field.")
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--work_dir", type=str, default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--question_type", nargs="+", default=None)
    parser.add_argument("--llm_model", type=str, default=None)
    parser.add_argument("--llm_base_url", type=str, default=None)
    parser.add_argument("--max_steps", type=int, default=None)
    parser.add_argument("--sample_ids", nargs="+", default=None)
    parser.add_argument("--executor_type", type=str, default=None,
                        choices=["code", "react", "single_pass"],
                        help="Executor variant: code (default, free-form Python), "
                             "react (one tool-call per step), "
                             "single_pass (code with max_steps=1, no planning/reflection)")
    parser.add_argument("--enable_reflection", action="store_true", default=None,
                        help="Enable self-reflection node after each execution step")
    parser.add_argument("--shuffle", action="store_true",
                        help="Shuffle samples before applying --limit (for random sampling)")
    parser.add_argument("--subsample", type=int, default=None, metavar="N",
                        help="Deterministically subsample N random samples (seed=42). "
                             "Shortcut for --shuffle --limit N.")
    return parser.parse_args()


class ServiceUnavailable(RuntimeError):
    """Stopped at a question boundary. No request was sent for this question."""


def check_paired_services(config):
    """Enabled only for dedicated local services, with one sample in flight."""
    tool = os.getenv("SPATIAL_PAIRED_TOOL_URL")
    if not tool:
        return
    import urllib.request
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    model = config.llm_base_url.rstrip("/").removesuffix("/v1")
    try:
        with client.open(model + "/health", timeout=10) as response:
            if response.status != 200:
                raise ValueError("model unavailable")
        if config.controller_mode != "notool":
            with client.open(tool + "/health", timeout=10) as response:
                health = json.load(response)
            if health.get("status") != "ok" or set(health.get("tools", [])) != {"spatial_SAM3", "spatial_Reconstruct"}:
                raise ValueError("incomplete tool service")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise ServiceUnavailable(str(exc)) from exc


async def worker(workflow, benchmark, sample, predictions, pred_file, semaphore, lock):
    """Process a single sample."""
    async with semaphore:
        if getattr(workflow, "_services_unavailable", False):
            raise ServiceUnavailable("Service interruption")
        try:
            check_paired_services(workflow.config)
        except ServiceUnavailable:
            workflow._services_unavailable = True
            raise
        sid = sample.sample_id
        run_result = None
        try:
            if hasattr(sample, "ensure_frames_loaded"):
                sample.ensure_frames_loaded()

            instruction = f"{sample.question}\n\n{benchmark.data_specific_prompt}"

            option_labels = []
            if hasattr(sample, "choices") and sample.choices:
                if isinstance(sample.choices, dict):
                    for letter, text in sample.choices.items():
                        option_labels.append(letter)
                        instruction += f"\n{letter}. {text}"
                elif isinstance(sample.choices, list):
                    for i, text in enumerate(sample.choices):
                        option_labels.append(chr(65+i))
                        instruction += f"\n{chr(65+i)}. {text}"

            run_result = await workflow.arun(
                instruction=instruction,
                images=sample.images,
                option_labels=option_labels or None,
                answer=sample.answer,
                session_id=str(sid),
                frame_indices=getattr(sample, "frame_indices", None),
                video_source=getattr(sample, "video", None),
                fps=getattr(sample, "fps", None),
                total_video_frames=getattr(sample, "total_video_frames", None),
                duration_sec=getattr(sample, "duration_sec", None),
                image_groups=getattr(sample, "image_groups", None),
                frame_indices_groups=getattr(sample, "frame_indices_groups", None),
                fps_per_video=getattr(sample, "fps_per_video", None),
                total_frames_per_video=getattr(sample, "total_frames_per_video", None),
                duration_per_video=getattr(sample, "duration_per_video", None),
                video_names=getattr(sample, "video_names", None),
                video_sources_per_video=getattr(sample, "video_sources_per_video", None),
                ref_images=getattr(sample, "ref_images", None),
                defer_report=True,
            )
            answer_text = run_result.get("final_answer", {}).get("text", "")
        except Exception as exc:
            from spatial_agent.mac.scoring import ContextBudgetError
            from spatial_agent.mac.notool import FreshAnswerFailed
            if isinstance(exc, FreshAnswerFailed):
                async with lock:
                    with open(os.path.join(workflow.config.work_dir, 'unscored.jsonl'), 'a') as handle:
                        handle.write(json.dumps(dict(sample_id=str(sid), status='fresh_failed_unscored',
                                                     error=str(exc),attempts=1)) + '\n')
                workflow.llm_client.pop_session_usage(str(sid))
                print(f'[Unscored] Sample {sid}: {exc}')
                return
            if (isinstance(exc, ContextBudgetError) and
                getattr(getattr(workflow, 'config', None), 'continue_on_context_exhaustion', False)):
                # No prediction, score or invented answer. Preserve trace and let
                # the batch proceed to independent samples using a fresh kernel reset.
                async with lock:
                    with open(os.path.join(workflow.config.work_dir, 'unscored.jsonl'), 'a') as handle:
                        handle.write(json.dumps(dict(sample_id=str(sid),
                            status='context_exhausted_unscored', error=str(exc))) + '\n')
                workflow.llm_client.pop_session_usage(str(sid))
                print(f'[Unscored] Sample {sid}: {exc}')
                return
            import traceback
            print(f"[Error] Sample {sid}: {exc}")
            traceback.print_exc()
            # Model format/tool failures already have native feedback paths.
            # An exception escaping the workflow is an interrupted task, not
            # an empty model prediction to silently score and continue.
            raise

        async with lock:
            predictions[sid] = answer_text
            gt = getattr(sample, "answer", None)
            entry = {"sample_id": str(sid), "content": answer_text}
            if run_result:
                entry['termination_reason'] = run_result.get('termination_reason')
                entry['forced'] = run_result.get('termination_reason') != 'completed'
                entry['step_count'] = run_result.get('step_count')
            if gt is not None:
                entry["ground_truth"] = str(gt)
            score = benchmark.evaluate_single(sample, answer_text)
            if score is not None:
                entry["result"] = score
            if run_result and "usage" in run_result:
                entry["usage"] = run_result["usage"]
            with open(pred_file, "a") as f:
                f.write(json.dumps(entry) + "\n")

            report_ctx = run_result.get("_report_context") if run_result else None
            if report_ctx and workflow.config.generate_report:
                try:
                    workflow.generate_report(
                        session_dir=report_ctx["session_dir"],
                        session_id=str(sid),
                        instruction=report_ctx["instruction"],
                        images=report_ctx["images"],
                        ground_truth=gt,
                        final_state=report_ctx["final_state"],
                        result_score=score,
                    )
                except Exception:
                    pass
            if workflow.config.compact_traces:
                from pathlib import Path
                session = Path(workflow.config.work_dir)/('session-'+str(sid))
                for media_name in ('show_images', 'vlm_queries', 'images'):
                    shutil.rmtree(session/media_name, ignore_errors=True)


async def main():
    args = parse_args()

    from spatial_agent.config import SpatialAgentConfig, set_config
    config = SpatialAgentConfig()

    # Apply in order so each layer wins over the previous:
    # dataset JSON → model JSON → CLI args.
    config.update_from_dataset_json(args.dataset)
    if args.model:
        config.update_from_model_json(args.model)
    config.update_from_args(args)

    # Default work_dir lives next to the spatial_agent package, not cwd.
    if not config.work_dir:
        _pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        model_short = config.llm_model.split("/")[-1][:30] if config.llm_model else "unknown"
        dir_name = f"spatial_{config.benchmark}_{model_short}"
        config.work_dir = os.path.join(_pkg_dir, "work_dir", dir_name)
    os.makedirs(config.work_dir, exist_ok=True)

    with open(os.path.join(config.work_dir, "config.json"), "w") as f:
        json.dump(config.to_dict(), f, indent=2, default=str)

    set_config(config)

    from spatial_agent.evals.factory import BenchmarkFactory
    benchmark = BenchmarkFactory.create_benchmark(
        config.benchmark, question_type=config.question_type
    )
    if benchmark is None:
        print("No benchmark selected.")
        return

    if args.subsample is not None:
        args.shuffle = True
        config.limit = args.subsample

    if config.sample_ids:
        id_set = set(config.sample_ids)
        benchmark.data = [s for s in benchmark.data if str(s.sample_id) in id_set]
    else:
        if args.shuffle:
            import random
            random.seed(42)
            random.shuffle(benchmark.data)
        if config.limit:
            benchmark.data = benchmark.data[: config.limit]

    print(f"Benchmark: {benchmark.__class__.__name__} ({len(benchmark)} samples)")

    # Freeze actual selected IDs/order and question/options identity, not merely
    # the random seed. No labels enter this cohort or the model context.
    cohort = []
    for sample in benchmark:
        inputs = dict(question=sample.question, choices=getattr(sample, 'choices', None),
                      instruction_suffix=benchmark.data_specific_prompt, video=getattr(sample, 'video', None))
        if getattr(sample, 'video_paths', None):
            inputs['video_paths'] = [os.path.relpath(path, benchmark.data_path) for path in sample.video_paths]
        digest = hashlib.sha256(json.dumps(inputs, ensure_ascii=False, sort_keys=True,
                                           default=str).encode()).hexdigest()
        cohort.append({"sample_id": str(sample.sample_id), "input_sha256": digest})
    cohort_path = os.path.join(config.work_dir, 'cohort.json')
    if os.path.exists(cohort_path):
        with open(cohort_path) as f:
            if json.load(f) != cohort:
                raise RuntimeError('Selected question IDs/order/content changed; use a new output directory')
    else:
        with open(cohort_path, 'w') as f:
            json.dump(cohort, f, indent=2)

    pred_file = os.path.join(config.work_dir, "predictions.jsonl")
    completed_ids = set()
    if args.resume and os.path.exists(pred_file):
        with open(pred_file) as f:
            for line in f:
                try:
                    entry = json.loads(line.strip())
                    completed_ids.add(str(entry["sample_id"]))
                except Exception:
                    pass
        print(f"Resuming: {len(completed_ids)} samples already completed.")
    elif not args.resume:
        # Fresh run: clear stale predictions and session logs before re-running.
        if os.path.exists(pred_file):
            os.remove(pred_file)
        for entry in os.listdir(config.work_dir):
            if entry.startswith("session-"):
                shutil.rmtree(os.path.join(config.work_dir, entry), ignore_errors=True)

    from spatial_agent.workflow import SpatialAgentWorkflow
    if config.controller_mode == "notool":
        from spatial_agent.mac.notool import NoToolWorkflow
        workflow = NoToolWorkflow(config)
    else:
        workflow = SpatialAgentWorkflow(config)

    semaphore = asyncio.Semaphore(config.concurrency)
    lock = asyncio.Lock()
    predictions: Dict = {}

    if args.resume:
        for sid in completed_ids:
            predictions[sid] = ""  # placeholder

    if args.resume:
        terminal_path = os.path.join(config.work_dir, "unscored.jsonl")
        if os.path.isfile(terminal_path):
            with open(terminal_path) as terminal:
                completed_ids.update(str(row["sample_id"]) for row in map(json.loads, terminal)
                                     if row["status"] in ("context_exhausted_unscored", "invalid_recovery_unscored", "fresh_failed_unscored"))

    tasks = []
    for sample in benchmark:
        if str(sample.sample_id) in completed_ids:
            continue
        tasks.append(
            asyncio.create_task(worker(workflow, benchmark, sample, predictions, pred_file, semaphore, lock))
        )

    if tasks:
        try:
            await tqdm.gather(*tasks, desc=f"Evaluating {benchmark.__class__.__name__}")
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await workflow.llm_client.close()
            if hasattr(workflow, "_kernel_pool"):
                await workflow._kernel_pool.shutdown_all()
            raise
    else:
        print("All samples already completed.")

    all_preds = {}
    if os.path.exists(pred_file):
        with open(pred_file) as f:
            for line in f:
                try:
                    entry = json.loads(line.strip())
                    all_preds[entry["sample_id"]] = entry["content"]
                except Exception:
                    pass

    if config.continue_on_context_exhaustion:
        import copy
        # Keep native scoring rules, but never score an interrupted sample as
        # an empty answer. The original cohort remains frozen and visible.
        completed = {str(sid) for sid in all_preds}
        missing = [str(s.sample_id) for s in benchmark.data if str(s.sample_id) not in completed]
        # Preserve native reports for submitted answers. Paired comparisons use
        # a per-question mean on the full cohort, including terminal failures.
        with open(os.path.join(config.work_dir, 'completion_status.json'), 'w') as handle:
            json.dump(dict(complete=not missing, committed=len(completed),
                           cohort_size=len(benchmark.data), unscored_sample_ids=missing), handle, indent=2)
        submitted_benchmark = copy.copy(benchmark)
        submitted_benchmark.data = [s for s in benchmark.data if str(s.sample_id) in completed]
        if submitted_benchmark.data:
            submitted_benchmark.evaluate(all_preds, output_dir=config.work_dir)
        if config.spatial_protocol == "v3-lanes" and config.benchmark in ("vsibench_unbiased", "omni3d", "osibench"):
            by_id = {str(k): v for k, v in all_preds.items()}
            scores = [benchmark.evaluate_single(s, by_id[str(s.sample_id)]) for s in submitted_benchmark.data]
            terminals = set()
            if missing:
                with open(os.path.join(config.work_dir, 'unscored.jsonl')) as terminal:
                    terminals = {str(r["sample_id"]) for r in map(json.loads, terminal)
                                 if r["status"] in ("context_exhausted_unscored", "invalid_recovery_unscored", "fresh_failed_unscored")}
            if set(missing) != terminals:
                raise RuntimeError("Some missing questions have no terminal record")
            with open(os.path.join(config.work_dir, "paired_metrics.json"), "w") as handle:
                json.dump(dict(metric="mean_per_question", total=len(benchmark.data),
                               submitted=len(scores), terminal_failures=len(missing),
                               score_sum=sum(scores), mean=sum(scores)/len(benchmark.data)), handle, indent=2)
        if missing:
            print(f'INCOMPLETE: {len(missing)} unsubmitted samples remain unscored; see completion_status.json')
    else:
        benchmark.evaluate(all_preds, output_dir=config.work_dir)

    await workflow.llm_client.close()
    if hasattr(workflow, "_kernel_pool"):
        await workflow._kernel_pool.shutdown_all()

    print(f"\nResults saved to: {config.work_dir}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ServiceUnavailable as exc:
        print(f"[Service] Paused before next question: {exc}", flush=True)
        raise SystemExit(75)
