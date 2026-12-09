"""Train the optional DimaCore Transformer from UTF-8 text examples."""
from __future__ import annotations

import argparse
from pathlib import Path

from assistant.dimacore_memory import get_memory_profile
from assistant.dimacore_transformer import (
    ByteTokenizer, DimaCoreTransformer, TransformerConfig, save_checkpoint,
)


def train(data_path, output_path, steps=1000, learning_rate=3e-4, device="auto"):
    try:
        import torch
        import torch.nn.functional as F
    except ImportError as exc:
        raise SystemExit(
            "Для обучения Transformer установи PyTorch с https://pytorch.org/get-started/locally/"
        ) from exc

    text = Path(data_path).read_text(encoding="utf-8")
    tokenizer = ByteTokenizer()
    tokens = tokenizer.encode(text, add_bos=True, add_eos=True)
    profile = get_memory_profile()
    config = TransformerConfig.from_memory_profile(profile)
    if len(tokens) < config.context + 2:
        raise ValueError("В training_data.txt слишком мало текста для выбранного контекста.")

    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    target_device = torch.device(device)
    model = DimaCoreTransformer(config).to(target_device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    batch_size = max(1, min(profile.batch_size, 8))
    accumulation = max(1, profile.gradient_accumulation)
    model.train()

    data = torch.tensor(tokens, dtype=torch.long)
    for step in range(1, steps + 1):
        optimizer.zero_grad(set_to_none=True)
        total_loss = 0.0
        for _ in range(accumulation):
            starts = torch.randint(0, len(data) - config.context - 1, (batch_size,))
            x = torch.stack([data[s:s + config.context] for s in starts]).to(target_device)
            y = torch.stack([data[s + 1:s + config.context + 1] for s in starts]).to(target_device)
            logits = model(x)
            loss = F.cross_entropy(logits.reshape(-1, config.vocab_size), y.reshape(-1))
            (loss / accumulation).backward()
            total_loss += float(loss.detach())
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 50 == 0 or step == steps:
            print(
                f"step {step}/{steps} · loss {total_loss / accumulation:.4f} "
                f"· device {target_device} · RAM profile {profile.tier}"
            )

    save_checkpoint(output_path, model, optimizer=optimizer, step=steps)
    return config


def main():
    parser = argparse.ArgumentParser(description="Обучение DimaCore Transformer")
    parser.add_argument("--data", default="training_data.txt")
    parser.add_argument("--output", default="brain/dimacore_transformer.pt")
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    if not 1 <= args.steps <= 1_000_000:
        parser.error("--steps должен быть в диапазоне 1..1000000")
    config = train(args.data, args.output, args.steps, args.learning_rate, args.device)
    print("Чекпойнт сохранён. Конфигурация:", config.to_dict())


if __name__ == "__main__":
    main()
