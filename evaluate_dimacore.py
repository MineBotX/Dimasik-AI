"""Offline evaluation utility for a trained DimaCore Transformer checkpoint.

Reports byte-level validation loss/perplexity and deterministic greedy samples.
This is a diagnostic, not a benchmark against commercial models.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from assistant.dimacore_transformer import ByteTokenizer, load_checkpoint, torch


def evaluate(checkpoint: Path, corpus: Path, sample_prompts: list[str], device: str = "auto"):
    if torch is None:
        raise SystemExit("Для оценки установи PyTorch.")
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA недоступна.")
    model, payload = load_checkpoint(checkpoint, map_location=device)
    model.to(device).eval()
    tokenizer = ByteTokenizer()
    raw = corpus.read_text(encoding="utf-8")
    ids = tokenizer.encode(raw, add_bos=True, add_eos=True)
    context = model.config.context
    if len(ids) <= context:
        raise ValueError(f"Корпус должен содержать больше {context} токенов.")
    data = torch.tensor(ids, dtype=torch.long, device=device)
    # Evaluate all non-overlapping windows; include the final partial window
    # only when it contains at least two tokens.
    losses = []
    with torch.inference_mode():
        for start in range(0, len(data) - 1, context):
            x = data[start:min(start + context, len(data) - 1)]
            y = data[start + 1:min(start + context + 1, len(data))]
            if x.numel() == 0:
                continue
            logits = model(x.unsqueeze(0))
            losses.append(torch.nn.functional.cross_entropy(
                logits.reshape(-1, model.config.vocab_size), y.reshape(-1),
                reduction="sum"
            ))
    total_loss = torch.stack(losses).sum()
    token_count = sum(min(context, len(data) - 1 - start)
                      for start in range(0, len(data) - 1, context))
    mean_loss = float(total_loss / max(1, token_count))
    result = {
        "checkpoint": str(checkpoint),
        "training_step": int(payload.get("step", 0)),
        "device": device,
        "parameters": sum(p.numel() for p in model.parameters()),
        "context": context,
        "evaluation_tokens": token_count,
        "byte_cross_entropy": mean_loss,
        "byte_perplexity": math.exp(min(mean_loss, 80.0)),
        "samples": [],
        "warning": "Byte-level metrics are not comparable to BPE-token metrics or other model families.",
    }
    with torch.inference_mode():
        for prompt in sample_prompts:
            prompt_ids = tokenizer.encode(prompt, add_bos=True)
            prompt_ids = prompt_ids[-context:]
            x = torch.tensor([prompt_ids], dtype=torch.long, device=device)
            generated = model.generate(
                x, max_new_tokens=min(256, context), temperature=1.0,
                top_k=1, top_p=1.0, repetition_penalty=1.0,
            )
            answer = tokenizer.decode(generated[0, len(prompt_ids):].tolist())
            result["samples"].append({"prompt": prompt, "completion": answer})
    return result


def main():
    parser = argparse.ArgumentParser(description="Оценка DimaCore Transformer")
    parser.add_argument("--checkpoint", type=Path, default=Path("brain/dimacore_transformer.best.pt"))
    parser.add_argument("--corpus", type=Path, required=True,
                        help="Отдельный от обучающего корпуса тестовый текст")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--prompt", action="append", default=[],
                        help="Проверочный запрос; можно указать несколько раз")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report = evaluate(args.checkpoint, args.corpus, args.prompt, args.device)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
