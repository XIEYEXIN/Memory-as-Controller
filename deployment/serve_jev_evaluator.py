"""Score SpatialClaw's text-only evaluator records with VideoJev-4B's choice head."""
import argparse
import importlib
import json
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
import torch
import uvicorn

MODEL = "VideoJev-4B"
CHECKPOINT_ID = "c423395c-4193-4295-bb59-64673acefb11"


class TextChoiceEngine:
    def __init__(self, checkpoint, device, max_length):
        from transformers import AutoModel, AutoTokenizer

        self.model = AutoModel.from_pretrained(
            str(checkpoint), trust_remote_code=True, local_files_only=True,
            dtype=torch.bfloat16, attn_implementation="sdpa",
        ).to(device).prepare_for_inference()
        if self.model.config.checkpoint_id != CHECKPOINT_ID:
            raise ValueError("Expected the VideoJev-4B checkpoint")
        self.tokenizer = AutoTokenizer.from_pretrained(str(checkpoint), local_files_only=True, trust_remote_code=True)
        package = type(self.model).__module__.rsplit(".", 1)[0]
        self.processing = importlib.import_module(package + ".processing_videojev")
        self.max_length = min(max_length, self.model.config.backbone_config.text_config.max_position_embeddings)

    @torch.inference_mode()
    def predict(self, request):
        rubric, state, options = (request[k] for k in ("rubric", "state", "options"))
        if (not isinstance(rubric, str) or not isinstance(state, dict) or
                not isinstance(options, list) or len(options) != 3):
            raise ValueError("Expected a rubric, evaluator record, and three score descriptions")
        # JSON escapes preserve literal control-token text inside tool outputs as ordinary evidence.
        record = json.dumps(state, ensure_ascii=False).replace("<", r"\u003c")
        question = rubric + "\nEvaluator record:\n" + record
        suffix = self.processing.suffix({"task": "choice", "query": question, "options": options}, [])
        prompt = self.tokenizer.apply_chat_template([{"role": "user", "content": suffix}],
                                                    tokenize=False, add_generation_prompt=False)
        ids = self.tokenizer.encode(prompt, add_special_tokens=False, return_tensors="pt")
        if ids.shape[1] > self.max_length:
            raise ValueError(f"Complete evaluator record has {ids.shape[1]} tokens, limit {self.max_length}")
        ids = ids.to(self.model.device)
        marks = (ids[0] == self.tokenizer.convert_tokens_to_ids(self.processing.OPTION_END)).nonzero().flatten()
        decide = (ids[0] == self.tokenizer.convert_tokens_to_ids(self.processing.DECIDE)).nonzero().flatten()
        if len(marks) != 3 or len(decide) != 1 or marks[-1] >= decide[0]:
            raise ValueError("Invalid choice markers in evaluator input")
        # predict_video requires actual pixels. For a text record use the same language backbone
        # and trained option/query readouts, with normal text positions and no visual slots.
        hidden = self.model.backbone.language_model(input_ids=ids, use_cache=False).last_hidden_state[0]
        logits = self.model.head(hidden[marks][None], hidden[decide])
        probs = logits.float().softmax(-1)[0]
        return dict(model=MODEL, checkpoint_id=CHECKPOINT_ID, input_mode="text_only",
                    answer_index=int(probs.argmax()), probabilities=probs.tolist(),
                    usage={"input_tokens": int(ids.shape[1])})


def create_app(engine):
    app = FastAPI()
    lock = Lock()

    @app.post("/predict")
    def predict(request: dict):
        if set(request) != {"rubric", "state", "options"}:
            raise HTTPException(422, "Expected rubric, state, and options")
        try:
            with lock:
                return engine.predict(request)
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("/data/xyx/models/VideoJev-4B"))
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--port", type=int, default=18696)
    parser.add_argument("--max-length", type=int, default=65536)
    args = parser.parse_args()
    engine = TextChoiceEngine(args.checkpoint.resolve(), args.device, args.max_length)
    uvicorn.run(create_app(engine), host="127.0.0.1", port=args.port)
