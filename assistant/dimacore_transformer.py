"""Optional decoder-only Transformer implementation for DimaCore.

PyTorch is deliberately optional: the desktop app and legacy NumPy brain do not
need it. This is an untrained architecture until the user trains a checkpoint.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .dimacore_memory import DimaCoreMemoryProfile, get_memory_profile

VOCAB_SIZE = 259  # 256 UTF-8 byte values + PAD, BOS, EOS


@dataclass(frozen=True)
class TransformerConfig:
    vocab_size: int = VOCAB_SIZE
    width: int = 192
    layers: int = 3
    heads: int = 3
    context: int = 256
    dropout: float = 0.1

    @classmethod
    def from_memory_profile(cls, profile: DimaCoreMemoryProfile | None = None):
        profile = profile or get_memory_profile()
        return cls(
            width=profile.width,
            layers=profile.layers,
            heads=profile.heads,
            context=profile.context,
        )

    def to_dict(self) -> dict:
        return asdict(self)


class ByteTokenizer:
    """Lossless UTF-8 byte tokenizer; simple bootstrap tokenizer, not BPE."""

    PAD, BOS, EOS = 256, 257, 258

    def encode(self, text: str, add_bos: bool = True, add_eos: bool = False) -> list[int]:
        ids = list(str(text).encode("utf-8"))
        if add_bos:
            ids.insert(0, self.BOS)
        if add_eos:
            ids.append(self.EOS)
        return ids

    def decode(self, ids) -> str:
        data = bytes(int(token) for token in ids if 0 <= int(token) <= 255)
        return data.decode("utf-8", errors="replace")


try:
    import torch
    from torch import nn
    import torch.nn.functional as F
except ImportError:  # Optional dependency.
    torch = None
    nn = None
    F = None


if nn is not None:
    class CausalBlock(nn.Module):
        def __init__(self, config: TransformerConfig):
            super().__init__()
            self.norm1 = nn.LayerNorm(config.width)
            self.attention = nn.MultiheadAttention(
                config.width, config.heads, dropout=config.dropout, batch_first=True
            )
            self.norm2 = nn.LayerNorm(config.width)
            self.mlp = nn.Sequential(
                nn.Linear(config.width, config.width * 4),
                nn.GELU(),
                nn.Linear(config.width * 4, config.width),
                nn.Dropout(config.dropout),
            )

        def forward(self, x, causal_mask):
            normalized = self.norm1(x)
            attended, _ = self.attention(
                normalized, normalized, normalized,
                attn_mask=causal_mask, need_weights=False,
            )
            x = x + attended
            return x + self.mlp(self.norm2(x))


    class DimaCoreTransformer(nn.Module):
        def __init__(self, config: TransformerConfig | None = None):
            super().__init__()
            self.config = config or TransformerConfig.from_memory_profile()
            cfg = self.config
            self.token_embedding = nn.Embedding(cfg.vocab_size, cfg.width)
            self.position_embedding = nn.Embedding(cfg.context, cfg.width)
            self.blocks = nn.ModuleList([CausalBlock(cfg) for _ in range(cfg.layers)])
            self.norm = nn.LayerNorm(cfg.width)
            self.output = nn.Linear(cfg.width, cfg.vocab_size, bias=False)
            self.output.weight = self.token_embedding.weight

        def forward(self, token_ids):
            batch, length = token_ids.shape
            if length > self.config.context:
                raise ValueError("Sequence exceeds configured context length.")
            positions = torch.arange(length, device=token_ids.device)
            x = self.token_embedding(token_ids) + self.position_embedding(positions)[None, :, :]
            mask = torch.triu(
                torch.ones(length, length, device=token_ids.device, dtype=torch.bool),
                diagonal=1,
            )
            for block in self.blocks:
                x = block(x, mask)
            return self.output(self.norm(x))

        @torch.no_grad()
        def generate(self, token_ids, max_new_tokens=128, temperature=0.8, top_k=40):
            self.eval()
            temperature = max(0.05, float(temperature))
            for _ in range(max(1, min(2048, int(max_new_tokens)))):
                context = token_ids[:, -self.config.context:]
                logits = self(context)[:, -1, :] / temperature
                logits[:, ByteTokenizer.PAD] = float("-inf")
                logits[:, ByteTokenizer.BOS] = float("-inf")
                if top_k > 0:
                    k = min(int(top_k), logits.shape[-1])
                    threshold = torch.topk(logits, k).values[:, -1, None]
                    logits = logits.masked_fill(logits < threshold, float("-inf"))
                probs = F.softmax(logits, dim=-1)
                next_token = torch.multinomial(probs, num_samples=1)
                token_ids = torch.cat((token_ids, next_token), dim=1)
                if int(next_token[0, 0]) == ByteTokenizer.EOS:
                    break
            return token_ids
else:
    class DimaCoreTransformer:
        def __init__(self, *args, **kwargs):
            raise ImportError(
                "Для DimaCore Transformer нужен PyTorch. Установи его отдельно "
                "по инструкции https://pytorch.org/get-started/locally/."
            )


def save_checkpoint(path, model: DimaCoreTransformer, optimizer=None, step=0):
    if torch is None:
        raise ImportError("PyTorch не установлен.")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": 1,
        "config": model.config.to_dict(),
        "model": model.state_dict(),
        "step": int(step),
    }
    if optimizer is not None:
        payload["optimizer"] = optimizer.state_dict()
    temporary = target.with_suffix(target.suffix + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(target)


def load_checkpoint(path, map_location="cpu"):
    if torch is None:
        raise ImportError("Для загрузки Transformer нужен PyTorch.")
    payload = torch.load(Path(path), map_location=map_location, weights_only=False)
    if not isinstance(payload, dict) or payload.get("format") != 1:
        raise ValueError("Неподдерживаемый формат DimaCore Transformer.")
    config = TransformerConfig(**payload["config"])
    model = DimaCoreTransformer(config)
    model.load_state_dict(payload["model"], strict=True)
    return model, payload
