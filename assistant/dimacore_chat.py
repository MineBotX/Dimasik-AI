"""Chat adapter for the fixed ~150K-parameter DimaCore Transformer."""
from __future__ import annotations

from pathlib import Path

try:
    from .dimacore_transformer import ByteTokenizer, DimaCoreTransformer, TransformerConfig, load_checkpoint, torch
except ImportError:  # Direct execution / PyInstaller script-directory mode
    from dimacore_transformer import ByteTokenizer, DimaCoreTransformer, TransformerConfig, load_checkpoint, torch


TARGET_CONFIG = TransformerConfig(width=32, layers=11, heads=4, context=128)


def parameter_count(model) -> int:
    return sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)


class DimaCoreChatRuntime:
    def __init__(self, root: Path):
        self.checkpoint_dir = Path(root) / "brain"
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint = self.checkpoint_dir / "dimacore_150k.pt"
        self._model = None
        self._tokenizer = ByteTokenizer()

    @property
    def available(self) -> bool:
        return self.checkpoint.is_file() and torch is not None

    def load(self):
        if torch is None:
            raise RuntimeError("Для DimaCore Transformer установи PyTorch.")
        if not self.checkpoint.is_file():
            raise RuntimeError(
                "Обученные веса DimaCore 150K не найдены. "
                "Сначала выполни train_dimacore_transformer.py с параметром --target-150k."
            )
        if self._model is None:
            model, _payload = load_checkpoint(self.checkpoint, map_location="cpu")
            if model.config != TARGET_CONFIG:
                raise RuntimeError("Checkpoint имеет другую конфигурацию, ожидалась DimaCore 150K.")
            self._model = model.eval()
        return self._model

    def generate(self, prompt: str, conversation=None, max_tokens: int = 160) -> str:
        model = self.load()
        history = []
        for item in list(conversation or [])[-4:]:
            role = str(item.get("role", ""))
            content = str(item.get("content", "")).strip()
            if role in ("user", "assistant") and content:
                history.append(f"{role}: {content[:500]}")
        text = ("Ты — Димасик, экспериментальная языковая модель. Отвечай по-русски. "
                "Если не знаешь ответа, честно скажи об этом.\n"
                + ("\n".join(history) + "\n" if history else "")
                + "user: " + str(prompt).strip()[:1200] + "\nassistant:")
        ids = self._tokenizer.encode(text, add_bos=True)
        ids = ids[-(model.config.context - 1):]
        prompt_tensor = torch.tensor([ids], dtype=torch.long)
        output = model.generate(
            prompt_tensor, max_new_tokens=max(1, min(int(max_tokens), 256)),
            min_new_tokens=1, temperature=0.7, top_k=32, top_p=0.9,
            repetition_penalty=1.1,
        )
        answer = self._tokenizer.decode(output[0, len(ids):].tolist()).strip()
        if not answer:
            raise RuntimeError("DimaCore 150K не сгенерировал ответ. Проверь обучение модели.")
        return answer
