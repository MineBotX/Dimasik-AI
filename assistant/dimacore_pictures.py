"""DimaCore Pictures image-generation facade.

The first release reuses the project's verified local Stable Diffusion 1.5
GGUF engine. It is an image model integration, not a newly trained diffusion
checkpoint. A deterministic SVG fallback remains available without SD.
"""
from __future__ import annotations

from pathlib import Path

try:
    from .image_generator import LocalImageGenerator
    from .native_illustrator import NativeIllustrator
except ImportError:  # Direct execution / PyInstaller script-directory mode
    from image_generator import LocalImageGenerator
    from native_illustrator import NativeIllustrator


class DimaCorePictures:
    """Unified image interface: local SD neural generation, then SVG fallback."""

    name = "DimaCore Pictures"

    def __init__(self, root: Path):
        self.root = Path(root)
        self.diffusion = LocalImageGenerator(self.root)
        self.fallback = NativeIllustrator(self.root)

    @property
    def neural_model_installed(self) -> bool:
        return self.diffusion.model_installed

    def download_model(self, progress=None, cancel_event=None) -> None:
        self.diffusion.download_model(progress=progress, cancel_event=cancel_event)

    def generate(self, prompt: str, *, progress=None, width=512, height=512, steps=20) -> Path:
        if self.neural_model_installed:
            return self.diffusion.generate(
                prompt, progress=progress, width=width, height=height, steps=steps
            )
        return self.fallback.generate(prompt)
