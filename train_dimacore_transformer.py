"""Train DimaCore with validation, resumable checkpoints and safe device settings."""
from __future__ import annotations

import argparse
import hashlib
import math
from pathlib import Path

from assistant.dimacore_memory import get_memory_profile
from assistant.dimacore_transformer import (
    ByteTokenizer, DimaCoreTransformer, TransformerConfig,
    load_checkpoint, save_checkpoint, torch,
)


def _batch(data, batch_size, context, device):
    starts = torch.randint(0, len(data) - context - 1, (batch_size,))
    x = torch.stack([data[int(i):int(i) + context] for i in starts]).to(device)
    y = torch.stack([data[int(i) + 1:int(i) + context + 1] for i in starts]).to(device)
    return x, y


@torch.no_grad() if torch is not None else (lambda fn: fn)
def evaluate(model, data, batch_size, context, device, batches=8):
    """Deterministic validation over evenly spaced windows (no random re-sampling)."""
    if torch is None:
        raise ImportError("PyTorch is not installed")
    if len(data) <= context:
        raise ValueError("Validation data is shorter than the model context.")
    was_training = model.training
    model.eval()
    losses = []
    max_start = len(data) - context - 1
    count = max(1, min(int(batches), max_start + 1))
    starts = torch.linspace(0, max_start, steps=count).round().long().tolist()
    for start in starts:
        x = data[start:start + context].unsqueeze(0).to(device)
        y = data[start + 1:start + context + 1].unsqueeze(0).to(device)
        logits = model(x)
        losses.append(float(torch.nn.functional.cross_entropy(
            logits.reshape(-1, model.config.vocab_size), y.reshape(-1)
        )))
    model.train(was_training)
    return sum(losses) / len(losses)


def train(data_path, output_path, steps=1000, learning_rate=3e-4, device="auto",
          resume=False, save_every=250, validation_fraction=0.05, seed=42,
          patience=12, target_100k=False, target_150k=False, target_200k=False):
    if torch is None:
        raise SystemExit("Для обучения установи PyTorch: https://pytorch.org/get-started/locally/")
    if not 1 <= int(steps) <= 1_000_000:
        raise ValueError("steps должен быть в диапазоне 1..1000000")
    if not 0 < float(learning_rate) <= 0.01:
        raise ValueError("learning_rate должен быть в диапазоне (0, 0.01]")
    if not 0 < float(validation_fraction) < 0.5:
        raise ValueError("validation_fraction должен быть в диапазоне (0, 0.5)")
    if not 0 <= int(seed) <= 2**32 - 1:
        raise ValueError("seed должен быть в диапазоне 0..4294967295")
    if int(patience) < 0:
        raise ValueError("patience не может быть отрицательным; 0 отключает early stopping")
    torch.manual_seed(int(seed))
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(int(seed))
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("Запрошен CUDA, но PyTorch не обнаружил совместимую видеокарту")

    raw = Path(data_path).read_text(encoding="utf-8")
    data_sha256 = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if len(raw.strip()) < 1000:
        raise ValueError("Корпус слишком мал. Добавь хотя бы несколько тысяч символов качественного текста.")
    ids = ByteTokenizer().encode(raw, add_bos=True, add_eos=True)
    profile = get_memory_profile()
    if sum(bool(value) for value in (target_100k, target_150k, target_200k)) > 1:
        raise ValueError("Выбери только один фиксированный профиль: --target-100k, --target-150k или --target-200k")
    if target_200k:
        config = TransformerConfig(width=40, layers=9, heads=4, context=256)
    elif target_150k:
        config = TransformerConfig(width=32, layers=11, heads=4, context=128)
    elif target_100k:
        config = TransformerConfig(width=32, layers=7, heads=4, context=128)
    else:
        config = TransformerConfig.from_memory_profile(profile)
    split = max(config.context + 2, int(len(ids) * (1 - validation_fraction)))
    split = min(split, len(ids) - config.context - 2)
    train_data = torch.tensor(ids[:split], dtype=torch.long)
    val_data = torch.tensor(ids[split:], dtype=torch.long)
    if len(train_data) <= config.context + 1 or len(val_data) <= config.context + 1:
        raise ValueError("Недостаточно текста для обучающей и проверочной выборок.")

    target = Path(output_path)
    best_target = target.with_name(target.stem + ".best" + target.suffix)
    target_device = torch.device(device)
    batch_size = max(1, min(int(profile.batch_size), 8))
    accumulation = max(1, int(profile.gradient_accumulation))
    start_step = 0
    best_val_loss = float("inf")
    if resume:
        if not target.is_file():
            raise FileNotFoundError(f"Чекпойнт для продолжения не найден: {target}")
        model, payload = load_checkpoint(target, map_location=target_device)
        if model.config != config:
            raise ValueError("Профиль памяти изменился: конфигурация чекпойнта не совпадает. Запусти без --resume.")
        model = model.to(target_device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.1, betas=(0.9, 0.95))
        previous_metadata = payload.get("metadata", {})
        if isinstance(previous_metadata, dict):
            previous_hash = previous_metadata.get("data_sha256")
            if previous_hash and previous_hash != data_sha256:
                raise ValueError("Корпус изменился после предыдущего запуска. Продолжение с --resume отменено, чтобы не смешивать разные данные.")
            if best_target.is_file():
                saved_best = previous_metadata.get("best_validation_loss")
                if saved_best is not None and math.isfinite(float(saved_best)):
                    best_val_loss = float(saved_best)
        if "optimizer" in payload:
            optimizer.load_state_dict(payload["optimizer"])
        start_step = int(payload.get("step", 0))
    else:
        model = DimaCoreTransformer(config).to(target_device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.1, betas=(0.9, 0.95))

    use_amp = target_device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    model.train()
    stale_validations = 0
    for step in range(start_step + 1, start_step + int(steps) + 1):
        # Warm-up followed by cosine decay; learning rate never reaches zero.
        warmup = min(1.0, step / max(10, int(steps * 0.03)))
        progress = min(1.0, (step - start_step) / max(1, steps))
        lr = learning_rate * warmup * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * progress)))
        for group in optimizer.param_groups:
            group["lr"] = lr
        optimizer.zero_grad(set_to_none=True)
        running = 0.0
        for _ in range(accumulation):
            x, y = _batch(train_data, batch_size, config.context, target_device)
            with torch.autocast(device_type=target_device.type, dtype=torch.float16,
                                enabled=use_amp):
                logits = model(x)
                loss = torch.nn.functional.cross_entropy(
                    logits.reshape(-1, config.vocab_size), y.reshape(-1)
                )
            scaler.scale(loss / accumulation).backward()
            running += float(loss.detach())
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()

        should_validate = step == start_step + 1 or step % 50 == 0 or step == start_step + steps
        if should_validate:
            val_loss = evaluate(model, val_data, batch_size, config.context, target_device)
            print(f"step {step} · train {running / accumulation:.4f} · val {val_loss:.4f} "
                  f"· lr {lr:.2e} · {target_device} · RAM {profile.tier}")
            if not math.isfinite(val_loss):
                raise FloatingPointError("Validation loss стал NaN или бесконечным.")
            if val_loss < best_val_loss - 1e-5:
                best_val_loss = val_loss
                stale_validations = 0
                save_checkpoint(
                    best_target, model, optimizer, step,
                    metadata={"best_validation_loss": best_val_loss,
                              "train_tokens": len(train_data), "val_tokens": len(val_data),
                              "device": str(target_device), "ram_profile": profile.tier,
                              "data_sha256": data_sha256},
                )
            else:
                stale_validations += 1
        if save_every > 0 and (step % save_every == 0 or step == start_step + steps):
            save_checkpoint(target, model, optimizer, step,
                            metadata={"train_tokens": len(train_data), "val_tokens": len(val_data),
                                      "device": str(target_device), "ram_profile": profile.tier,
                                      "data_sha256": data_sha256,
                                      "best_validation_loss": best_val_loss})
        if patience and should_validate and stale_validations >= int(patience):
            print(f"Early stopping: validation loss не улучшался {patience} проверок подряд.")
            break
    return config


def main():
    parser = argparse.ArgumentParser(description="Обучение DimaCore Transformer")
    parser.add_argument("--data", default="training_data.txt")
    parser.add_argument("--output", default="brain/dimacore_transformer.pt")
    parser.add_argument("--steps", type=int, default=1000, help="число дополнительных шагов обучения")
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--resume", action="store_true", help="продолжить обучение из --output")
    parser.add_argument("--save-every", type=int, default=250)
    parser.add_argument("--validation-fraction", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42, help="seed для воспроизводимого старта обучения")
    parser.add_argument("--patience", type=int, default=12,
                        help="остановка после N проверок без улучшения; 0 отключает")
    parser.add_argument("--target-100k", action="store_true",
                        help="фиксированная конфигурация DimaCore на 100 672 параметра")
    parser.add_argument("--target-150k", action="store_true",
                        help="фиксированная конфигурация DimaCore на 151 104 параметра")
    parser.add_argument("--target-200k", action="store_true",
                        help="фиксированная конфигурация DimaCore примерно на 200 тысяч параметров (199 920)")
    args = parser.parse_args()
    if args.save_every < 0:
        parser.error("--save-every не может быть отрицательным")
    config = train(args.data, args.output, args.steps, args.learning_rate, args.device,
                   args.resume, args.save_every, args.validation_fraction, args.seed,
                   args.patience, args.target_100k, args.target_150k, args.target_200k)
    print("Конфигурация DimaCore:", config.to_dict())


if __name__ == "__main__":
    main()
