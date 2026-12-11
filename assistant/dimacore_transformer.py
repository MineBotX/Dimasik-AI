"""DimaCore decoder-only language model (optional PyTorch component).

This is an architecture and training runtime, not a pretrained model. Train it on
licensed, high-quality text before expecting useful language generation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import math

from .dimacore_memory import DimaCoreMemoryProfile, get_memory_profile

VOCAB_SIZE = 259  # UTF-8 bytes plus PAD/BOS/EOS
CHECKPOINT_FORMAT = 2


@dataclass(frozen=True)
class TransformerConfig:
    vocab_size: int = VOCAB_SIZE
    width: int = 192
    layers: int = 4
    heads: int = 4
    context: int = 512
    dropout: float = 0.1
    mlp_ratio: int = 4

    def __post_init__(self):
        if self.vocab_size < VOCAB_SIZE:
            raise ValueError("vocab_size must include all byte and special tokens")
        if self.width < 16 or self.layers < 1 or self.heads < 1:
            raise ValueError("width, layers and heads must be positive")
        if self.width % self.heads:
            raise ValueError("width must be divisible by heads")
        if self.context < 8 or self.mlp_ratio < 2:
            raise ValueError("context must be >= 8 and mlp_ratio >= 2")
        if not 0 <= self.dropout < 1:
            raise ValueError("dropout must be in [0, 1)")

    @classmethod
    def from_memory_profile(cls, profile: DimaCoreMemoryProfile | None = None):
        profile = profile or get_memory_profile()
        return cls(width=profile.width, layers=profile.layers, heads=profile.heads,
                   context=profile.context)

    def to_dict(self) -> dict:
        return asdict(self)


class ByteTokenizer:
    """Lossless UTF-8 tokenizer. Byte-level tokens are simple, not compute-efficient."""
    PAD, BOS, EOS = 256, 257, 258

    def encode(self, text: str, add_bos: bool = True, add_eos: bool = False) -> list[int]:
        ids = list(str(text).encode("utf-8"))
        if add_bos:
            ids.insert(0, self.BOS)
        if add_eos:
            ids.append(self.EOS)
        return ids

    def decode(self, ids) -> str:
        return bytes(int(x) for x in ids if 0 <= int(x) <= 255).decode("utf-8", errors="replace")


try:
    import torch
    from torch import nn
    import torch.nn.functional as F
except ImportError:
    torch = nn = F = None


if nn is not None:
    class RMSNorm(nn.Module):
        def __init__(self, width: int, eps: float = 1e-6):
            super().__init__()
            self.weight = nn.Parameter(torch.ones(width))
            self.eps = eps

        def forward(self, x):
            scale = torch.rsqrt(x.float().pow(2).mean(dim=-1, keepdim=True) + self.eps)
            return (x * scale.to(dtype=x.dtype)) * self.weight


    class CausalSelfAttention(nn.Module):
        def __init__(self, config: TransformerConfig):
            super().__init__()
            self.heads = config.heads
            self.head_dim = config.width // config.heads
            self.qkv = nn.Linear(config.width, 3 * config.width, bias=False)
            self.proj = nn.Linear(config.width, config.width, bias=False)
            self.attn_dropout = config.dropout
            self.resid_dropout = nn.Dropout(config.dropout)

        def forward(self, x):
            batch, length, width = x.shape
            q, k, v = self.qkv(x).chunk(3, dim=-1)
            shape = (batch, length, self.heads, self.head_dim)
            q = q.view(shape).transpose(1, 2)
            k = k.view(shape).transpose(1, 2)
            v = v.view(shape).transpose(1, 2)
            # PyTorch SDPA uses a fused causal kernel when the device supports it.
            out = F.scaled_dot_product_attention(
                q, k, v, is_causal=True,
                dropout_p=self.attn_dropout if self.training else 0.0,
            )
            out = out.transpose(1, 2).contiguous().view(batch, length, width)
            return self.resid_dropout(self.proj(out))


    class SwiGLU(nn.Module):
        def __init__(self, width: int, ratio: int, dropout: float):
            super().__init__()
            hidden = int(width * ratio * 2 / 3)
            hidden = ((hidden + 7) // 8) * 8
            self.gate = nn.Linear(width, hidden, bias=False)
            self.value = nn.Linear(width, hidden, bias=False)
            self.proj = nn.Linear(hidden, width, bias=False)
            self.dropout = nn.Dropout(dropout)

        def forward(self, x):
            return self.dropout(self.proj(F.silu(self.gate(x)) * self.value(x)))


    class CausalBlock(nn.Module):
        def __init__(self, config: TransformerConfig):
            super().__init__()
            self.norm1 = RMSNorm(config.width)
            self.attention = CausalSelfAttention(config)
            self.norm2 = RMSNorm(config.width)
            self.mlp = SwiGLU(config.width, config.mlp_ratio, config.dropout)

        def forward(self, x):
            x = x + self.attention(self.norm1(x))
            return x + self.mlp(self.norm2(x))


    class DimaCoreTransformer(nn.Module):
        def __init__(self, config: TransformerConfig | None = None):
            super().__init__()
            self.config = config or TransformerConfig.from_memory_profile()
            cfg = self.config
            self.token_embedding = nn.Embedding(cfg.vocab_size, cfg.width)
            self.position_embedding = nn.Embedding(cfg.context, cfg.width)
            self.embedding_dropout = nn.Dropout(cfg.dropout)
            self.blocks = nn.ModuleList(CausalBlock(cfg) for _ in range(cfg.layers))
            self.norm = RMSNorm(cfg.width)
            self.output = nn.Linear(cfg.width, cfg.vocab_size, bias=False)
            self.output.weight = self.token_embedding.weight
            self.apply(self._init_weights)
            # Re-tie after module initialization.
            self.output.weight = self.token_embedding.weight

        @staticmethod
        def _init_weights(module):
            if isinstance(module, nn.Linear):
                nn.init.normal_(module.weight, mean=0.0, std=0.02)
            elif isinstance(module, nn.Embedding):
                nn.init.normal_(module.weight, mean=0.0, std=0.02)

        def forward(self, token_ids):
            if token_ids.ndim != 2:
                raise ValueError("token_ids must have shape [batch, sequence]")
            batch, length = token_ids.shape
            if length < 1 or length > self.config.context:
                raise ValueError("Sequence length is outside configured context.")
            if torch.any(token_ids < 0) or torch.any(token_ids >= self.config.vocab_size):
                raise ValueError("token id is outside configured vocabulary")
            positions = torch.arange(length, device=token_ids.device)
            x = self.embedding_dropout(
                self.token_embedding(token_ids) + self.position_embedding(positions)[None, :, :]
            )
            for block in self.blocks:
                x = block(x)
            return self.output(self.norm(x))

        @torch.no_grad()
        def generate(self, token_ids, max_new_tokens=128, temperature=0.8, top_k=40,
                     top_p=0.92, repetition_penalty=1.08):
            if token_ids.ndim != 2 or token_ids.shape[0] != 1:
                raise ValueError("generate currently expects one prompt (batch size 1)")
            if not 0 < float(temperature) <= 5:
                raise ValueError("temperature must be in (0, 5]")
            if not 0 < float(top_p) <= 1:
                raise ValueError("top_p must be in (0, 1]")
            self.eval()
            for _ in range(max(0, min(4096, int(max_new_tokens)))):
                context = token_ids[:, -self.config.context:]
                logits = self(context)[:, -1, :].float()
                logits[:, ByteTokenizer.PAD] = -torch.inf
                logits[:, ByteTokenizer.BOS] = -torch.inf
                if repetition_penalty > 1:
                    seen = torch.unique(token_ids[0])
                    seen = seen[(seen != ByteTokenizer.EOS) & (seen < VOCAB_SIZE)]
                    logits[:, seen] = torch.where(
                        logits[:, seen] < 0, logits[:, seen] * repetition_penalty,
                        logits[:, seen] / repetition_penalty,
                    )
                logits = logits / float(temperature)
                if top_k > 0:
                    k = min(int(top_k), logits.shape[-1])
                    cutoff = torch.topk(logits, k).values[:, -1, None]
                    logits = logits.masked_fill(logits < cutoff, -torch.inf)
                probs = F.softmax(logits, dim=-1)
                if top_p < 1:
                    sorted_probs, sorted_idx = torch.sort(probs, descending=True)
                    remove = sorted_probs.cumsum(-1) - sorted_probs >= top_p
                    remove[:, 0] = False
                    probs.scatter_(1, sorted_idx, sorted_probs.masked_fill(remove, 0.0))
                    probs = probs / probs.sum(dim=-1, keepdim=True)
                next_token = torch.multinomial(probs, num_samples=1)
                token_ids = torch.cat((token_ids, next_token), dim=1)
                if int(next_token[0, 0]) == ByteTokenizer.EOS:
                    break
            return token_ids
else:
    class DimaCoreTransformer:
        def __init__(self, *args, **kwargs):
            raise ImportError("Для DimaCore Transformer нужен PyTorch. Установи его: https://pytorch.org/get-started/locally/.")


def save_checkpoint(path, model: DimaCoreTransformer, optimizer=None, step=0, metadata=None):
    if torch is None:
        raise ImportError("PyTorch не установлен.")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"format": CHECKPOINT_FORMAT, "config": model.config.to_dict(),
               "model": model.state_dict(), "step": int(step),
               "metadata": metadata or {}}
    if optimizer is not None:
        payload["optimizer"] = optimizer.state_dict()
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        torch.save(payload, temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def load_checkpoint(path, map_location="cpu"):
    if torch is None:
        raise ImportError("Для загрузки Transformer нужен PyTorch.")
    # Checkpoints are user-created local files. weights_only avoids arbitrary pickle globals.
    try:
        payload = torch.load(Path(path), map_location=map_location, weights_only=True)
    except TypeError:  # Older supported PyTorch releases.
        payload = torch.load(Path(path), map_location=map_location)
    if not isinstance(payload, dict) or payload.get("format") != CHECKPOINT_FORMAT:
        raise ValueError("Неподдерживаемый формат DimaCore Transformer (ожидается v2).")
    config = TransformerConfig(**payload["config"])
    model = DimaCoreTransformer(config)
    model.load_state_dict(payload["model"], strict=True)
    return model, payload
