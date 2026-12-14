"""Train DimaCore Pictures as an SD 1.5 LoRA adapter.

Dataset layout:
  dataset/
    metadata.jsonl
    images/
      0001.jpg
      0002.png

Each metadata.jsonl line: {"file_name":"images/0001.jpg","text":"caption"}
This is a fine-tune of an open base model, not training a diffusion model from scratch.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import torch
import torch.nn.functional as F
from PIL import Image
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms
from transformers import CLIPTextModel, CLIPTokenizer
from diffusers import AutoencoderKL, DDPMScheduler, StableDiffusionPipeline, UNet2DConditionModel
from peft import LoraConfig
from peft.utils import get_peft_model_state_dict
from diffusers.utils.state_dict_utils import convert_state_dict_to_diffusers


class CaptionedImages(Dataset):
    def __init__(self, root: Path, tokenizer, resolution: int):
        self.root = root
        manifest = root / "metadata.jsonl"
        if not manifest.is_file():
            raise FileNotFoundError(f"Missing {manifest}")
        self.items = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not self.items:
            raise ValueError("metadata.jsonl is empty")
        self.tokenizer = tokenizer
        self.transform = transforms.Compose([
            transforms.Resize(resolution, interpolation=transforms.InterpolationMode.BILINEAR),
            transforms.CenterCrop(resolution),
            transforms.RandomHorizontalFlip(),
            transforms.ToTensor(),
            transforms.Normalize([0.5], [0.5]),
        ])

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        item = self.items[index]
        path = (self.root / item["file_name"]).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("Dataset path escapes dataset directory")
        image = Image.open(path).convert("RGB")
        pixels = self.transform(image)
        tokens = self.tokenizer(
            item["text"], max_length=self.tokenizer.model_max_length,
            padding="max_length", truncation=True, return_tensors="pt"
        ).input_ids[0]
        return {"pixel_values": pixels, "input_ids": tokens}


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", type=Path, default=Path("training/dimacore_pictures_dataset"))
    p.add_argument("--output", type=Path, default=Path("brain/dimacore_pictures"))
    p.add_argument("--base-model", default="stable-diffusion-v1-5/stable-diffusion-v1-5")
    p.add_argument("--resolution", type=int, default=512)
    p.add_argument("--batch-size", type=int, default=1)
    p.add_argument("--gradient-accumulation", type=int, default=4)
    p.add_argument("--steps", type=int, default=1200)
    p.add_argument("--learning-rate", type=float, default=1e-4)
    p.add_argument("--rank", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--workers", type=int, default=2)
    return p.parse_args()


def main():
    args = parse_args()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA GPU is required for practical LoRA training; no training was started.")
    if args.resolution % 8:
        raise SystemExit("--resolution must be divisible by 8")
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda")
    dtype = torch.float16

    tokenizer = CLIPTokenizer.from_pretrained(args.base_model, subfolder="tokenizer")
    text_encoder = CLIPTextModel.from_pretrained(args.base_model, subfolder="text_encoder", torch_dtype=dtype)
    vae = AutoencoderKL.from_pretrained(args.base_model, subfolder="vae", torch_dtype=dtype)
    unet = UNet2DConditionModel.from_pretrained(args.base_model, subfolder="unet", torch_dtype=dtype)
    noise_scheduler = DDPMScheduler.from_pretrained(args.base_model, subfolder="scheduler")

    # Train attention LoRA only; keep the base model frozen.
    lora_config = LoraConfig(
        r=args.rank, lora_alpha=args.rank,
        target_modules=["to_q", "to_k", "to_v", "to_out.0"],
        lora_dropout=0.05, bias="none",
    )
    unet.add_adapter(lora_config)
    vae.requires_grad_(False).eval().to(device)
    text_encoder.requires_grad_(False).eval().to(device)
    unet.to(device)
    unet.enable_gradient_checkpointing()
    trainable = [p for p in unet.parameters() if p.requires_grad]
    if not trainable:
        raise RuntimeError("LoRA adapter parameters were not created")
    optimizer = torch.optim.AdamW(trainable, lr=args.learning_rate)

    dataset = CaptionedImages(args.dataset, tokenizer, args.resolution)
    loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=True, num_workers=args.workers, pin_memory=True)
    iterator = iter(loader)
    optimizer.zero_grad(set_to_none=True)
    update = 0
    micro_step = 0
    while update < args.steps:
        try:
            batch = next(iterator)
        except StopIteration:
            iterator = iter(loader)
            batch = next(iterator)
        pixels = batch["pixel_values"].to(device=device, dtype=dtype, non_blocking=True)
        input_ids = batch["input_ids"].to(device, non_blocking=True)
        with torch.no_grad():
            latents = vae.encode(pixels).latent_dist.sample() * vae.config.scaling_factor
            encoder_hidden_states = text_encoder(input_ids)[0]
        noise = torch.randn_like(latents)
        timesteps = torch.randint(0, noise_scheduler.config.num_train_timesteps, (latents.shape[0],), device=device).long()
        noisy_latents = noise_scheduler.add_noise(latents, noise, timesteps)
        prediction = unet(noisy_latents, timesteps, encoder_hidden_states).sample
        target = noise if noise_scheduler.config.prediction_type == "epsilon" else noise_scheduler.get_velocity(latents, noise, timesteps)
        loss = F.mse_loss(prediction.float(), target.float(), reduction="mean")
        (loss / args.gradient_accumulation).backward()
        micro_step += 1
        if micro_step % args.gradient_accumulation == 0:
            torch.nn.utils.clip_grad_norm_(trainable, 1.0)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            update += 1
            if update % 50 == 0 or update == 1:
                print(f"step={update}/{args.steps} loss={loss.item():.5f}", flush=True)

    args.output.mkdir(parents=True, exist_ok=True)
    adapter_state = get_peft_model_state_dict(unet)
    adapter_state = convert_state_dict_to_diffusers(adapter_state)
    StableDiffusionPipeline.save_lora_weights(
        save_directory=str(args.output),
        unet_lora_layers=adapter_state,
        safe_serialization=True,
    )
    (args.output / "training_config.json").write_text(json.dumps({
        "base_model": args.base_model, "steps": args.steps, "rank": args.rank,
        "resolution": args.resolution, "dataset_images": len(dataset),
        "seed": args.seed, "format": "diffusers-lora"
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved LoRA adapter to {args.output}", flush=True)


if __name__ == "__main__":
    main()
