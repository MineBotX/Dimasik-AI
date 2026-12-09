import unittest

from assistant.dimacore_memory import MemorySnapshot, choose_profile
from assistant.dimacore_transformer import (
    ByteTokenizer, DimaCoreTransformer, TransformerConfig, torch,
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

    @unittest.skipIf(torch is None, "PyTorch is an optional dependency")
    def test_transformer_forward_shape(self):
        import torch as torch_module
        config = TransformerConfig(width=24, layers=2, heads=3, context=16)
        model = DimaCoreTransformer(config)
        tokens = torch_module.randint(0, config.vocab_size, (2, 10))
        logits = model(tokens)
        self.assertEqual(tuple(logits.shape), (2, 10, config.vocab_size))


if __name__ == "__main__":
    unittest.main()
