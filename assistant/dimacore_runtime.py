"""Runtime adapter for the dedicated DimaCore Code checkpoint."""
from __future__ import annotations
from pathlib import Path
try:
    from .dimacore_transformer import ByteTokenizer, TransformerConfig, load_checkpoint, torch
except ImportError:  # Direct execution / PyInstaller script-directory mode
    from dimacore_transformer import ByteTokenizer, TransformerConfig, load_checkpoint, torch

CODE_TARGET_CONFIG = TransformerConfig(width=32, layers=7, heads=4, context=128)

class DimaCoreRuntime:
    """Runs only a trained checkpoint; random weights are never treated as useful."""
    def __init__(self, root: Path):
        self.root = Path(root)
        self.checkpoint = self.root / "brain" / "dimacore_code.pt"
        self._model = None
        self._tokenizer = ByteTokenizer()

    @property
    def available(self) -> bool:
        return self.checkpoint.is_file() and torch is not None

    def load(self):
        if not self.available:
            if torch is None:
                raise RuntimeError("Для DimaCore Code требуется PyTorch.")
            raise RuntimeError("Обученная модель DimaCore не найдена. Подготовь корпус кода и обучи Transformer.")
        if self._model is None:
            model, _payload = load_checkpoint(self.checkpoint, map_location="cpu")
            if model.config != CODE_TARGET_CONFIG:
                raise RuntimeError(
                    "Checkpoint DimaCore Code имеет неверную архитектуру. "
                    "Переобучи его командой train_dimacore_code.py --target-100k."
                )
            self._model = model.eval()
        return self._model

    def generate_code(self, prompt: str, conversation=None, max_tokens: int = 1024) -> str:
        if not str(prompt or "").strip():
            raise ValueError("Опиши задачу для генерации кода.")
        model = self.load()
        history = []
        for item in list(conversation or [])[-4:]:
            role = str(item.get("role", ""))
            content = str(item.get("content", "")).strip()
            if role in ("user", "assistant") and content:
                history.append(f"{role}: {content[:1200]}")
        prefix = ("Ты DimaCore Code, помощник-программист. Пиши корректный код. "
                  "Не утверждай, что код запускался, если его не запускали.\n"
                  + ("\n".join(history) + "\n" if history else "")
                  + "user: " + str(prompt).strip()[:5000] + "\nassistant: ")
        ids = self._tokenizer.encode(prefix, add_bos=True, add_eos=False)
        if len(ids) >= model.config.context:
            ids = ids[-(model.config.context - 1):]
        prompt_tensor = torch.tensor([ids], dtype=torch.long)
        output = model.generate(prompt_tensor, max_new_tokens=max(1, min(int(max_tokens), 2048)),
                                min_new_tokens=1, temperature=0.35, top_k=32,
                                top_p=0.9, repetition_penalty=1.12)
        generated = self._tokenizer.decode(output[0, len(ids):].tolist()).strip()
        if not generated:
            raise RuntimeError("DimaCore не сгенерировал продолжение. Продолжи обучение модели.")
        return generated
