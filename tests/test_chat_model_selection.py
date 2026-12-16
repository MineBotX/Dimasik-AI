"""Regression tests for the selectable chat model registry and dispatch."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "assistant" / "main.py").read_text(encoding="utf-8")
CODE_RUNTIME = (ROOT / "assistant" / "dimacore_runtime.py").read_text(encoding="utf-8")


class ChatModelSelectionTests(unittest.TestCase):
    def test_all_dimacore_models_are_offered_in_chat(self):
        for model in (
            "DimaCore 3.0 · NumPy",
            "DimaCore Transformer · 150K",
            "DimaCore Code · 100K",
            "DimaCore Pictures",
        ):
            with self.subTest(model=model):
                self.assertIn(model, MAIN)
        self.assertIn("values=CHAT_MODEL_OPTIONS", MAIN)

    def test_each_model_has_an_explicit_dispatch_path(self):
        self.assertIn('if model_name == "DimaCore 3.0 · NumPy":', MAIN)
        self.assertIn('if model_name == "DimaCore Transformer · 150K":', MAIN)
        self.assertIn('if model_name == "DimaCore Code · 100K":', MAIN)
        self.assertIn('if model_name == "DimaCore Pictures":', MAIN)
        self.assertIn("CODE_WRITER.dimacore.generate_code", MAIN)
        self.assertIn("DIMA_PICTURES.generate(text)", MAIN)

    def test_code_checkpoint_must_match_100k_profile(self):
        self.assertIn("TransformerConfig(width=32, layers=7, heads=4, context=128)", CODE_RUNTIME)
        self.assertIn("model.config != CODE_TARGET_CONFIG", CODE_RUNTIME)
        self.assertIn("--target-100k", CODE_RUNTIME)


if __name__ == "__main__":
    unittest.main()
