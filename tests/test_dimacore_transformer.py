import tempfile
import unittest
from pathlib import Path

from assistant.dimacore_memory import MemorySnapshot, choose_profile
from assistant.dimacore_transformer import (
    ByteTokenizer, DimaCoreTransformer, TransformerConfig, load_checkpoint,
    save_checkpoint, torch,
)


class DimaCoreTransformerTests(unittest.TestCase):
    def test_byte_tokenizer_round_trip_russian(self):
        tokenizer = ByteTokenizer()
        original = "Привет, DimaCore! 🚀"
        self.assertEqual(tokenizer.decode(tokenizer.encode(original)), original)

    def test_config_uses_ram_profile(self):
        profile = choose_profile(MemorySnapshot(32 * 1024**3, 24 * 1024**3))
        config = TransformerConfig.from_memory_profile(profile)
        self.assertEqual(config.width, profile.width)
        self.assertEqual(config.layers, profile.layers)
        self.assertEqual(config.context, profile.context)
        self.assertEqual(config.width % config.heads, 0)

    def test_config_rejects_invalid_head_dimensions(self):
        with self.assertRaises(ValueError):
            TransformerConfig(width=30, heads=4)
        with self.assertRaises(ValueError):
            TransformerConfig(context=4)

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_target_100k_parameter_count(self):
        config = TransformerConfig(width=32, layers=7, heads=4, context=128)
        model = DimaCoreTransformer(config)
        count = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
        self.assertEqual(count, 100672)

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_target_150k_parameter_count(self):
        config = TransformerConfig(width=32, layers=11, heads=4, context=128)
        model = DimaCoreTransformer(config)
        count = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
        self.assertEqual(count, 151104)

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_target_200k_parameter_count(self):
        config = TransformerConfig(width=40, layers=9, heads=4, context=256)
        model = DimaCoreTransformer(config)
        count = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
        self.assertEqual(count, 199920)

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_transformer_forward_shape(self):
        import torch as torch_module
        config = TransformerConfig(width=24, layers=2, heads=3, context=16)
        model = DimaCoreTransformer(config)
        tokens = torch_module.randint(0, config.vocab_size, (2, 10))
        logits = model(tokens)
        self.assertEqual(tuple(logits.shape), (2, 10, config.vocab_size))

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_attention_is_causal(self):
        import torch as torch_module
        torch_module.manual_seed(7)
        config = TransformerConfig(width=24, layers=2, heads=3, context=16, dropout=0)
        model = DimaCoreTransformer(config).eval()
        first = torch_module.tensor([[10, 11, 12, 13, 14]])
        changed_future = torch_module.tensor([[10, 11, 12, 99, 98]])
        with torch_module.no_grad():
            a = model(first)
            b = model(changed_future)
        torch_module.testing.assert_close(a[:, :3], b[:, :3])

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_generation_rejects_empty_prompt_and_invalid_sampling(self):
        import torch as torch_module
        model = DimaCoreTransformer(
            TransformerConfig(width=24, layers=1, heads=3, context=16, dropout=0)
        )
        with self.assertRaises(ValueError):
            model.generate(torch_module.empty((1, 0), dtype=torch_module.long))
        with self.assertRaises(ValueError):
            model.generate(torch_module.tensor([[ByteTokenizer.BOS]]), temperature=float("nan"))
        with self.assertRaises(ValueError):
            model.generate(torch_module.tensor([[ByteTokenizer.BOS]]), top_p=0)
        with self.assertRaises(ValueError):
            model.generate(torch_module.tensor([[ByteTokenizer.BOS]]), min_new_tokens=3,
                           max_new_tokens=2)

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_generation_never_emits_padding_or_bos(self):
        import torch as torch_module
        torch_module.manual_seed(11)
        model = DimaCoreTransformer(
            TransformerConfig(width=24, layers=1, heads=3, context=16, dropout=0)
        )
        prompt = torch_module.tensor([[ByteTokenizer.BOS, 72, 105]])
        generated = model.generate(prompt, max_new_tokens=8, temperature=0.8)
        self.assertFalse(torch_module.any(generated[0, prompt.shape[1]:] == ByteTokenizer.PAD))
        self.assertFalse(torch_module.any(generated[0, prompt.shape[1]:] == ByteTokenizer.BOS))

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_checkpoint_round_trip(self):
        config = TransformerConfig(width=24, layers=1, heads=3, context=16)
        model = DimaCoreTransformer(config)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "core.pt"
            save_checkpoint(path, model, step=17, metadata={"source": "unit-test"})
            restored, payload = load_checkpoint(path)
            self.assertEqual(restored.config, config)
            self.assertEqual(payload["step"], 17)
            self.assertEqual(payload["metadata"]["source"], "unit-test")


if __name__ == "__main__":
    unittest.main()
