import unittest

from assistant.dimacore_memory import MemorySnapshot, choose_profile


GIB = 1024 ** 3


class DimaCoreMemoryProfileTests(unittest.TestCase):
    def test_32_gb_machine_selects_large_profile_when_memory_is_available(self):
        profile = choose_profile(MemorySnapshot(32 * GIB, 24 * GIB, "test"))
        self.assertEqual(profile.tier, "xlarge")
        self.assertEqual(profile.width, 384)
        self.assertEqual(profile.context, 1024)

    def test_low_free_memory_downgrades_even_with_large_installed_ram(self):
        profile = choose_profile(MemorySnapshot(32 * GIB, 5 * GIB, "test"))
        self.assertEqual(profile.tier, "standard")
        self.assertLess(profile.width, 384)

    def test_tiny_memory_selects_minimal_profile(self):
        profile = choose_profile(MemorySnapshot(4 * GIB, GIB, "test"))
        self.assertEqual(profile.tier, "minimal")

    def test_profile_values_are_consistent(self):
        profile = choose_profile(MemorySnapshot(16 * GIB, 12 * GIB, "test"))
        self.assertGreaterEqual(profile.width, profile.heads)
        self.assertEqual(profile.width % profile.heads, 0)
        self.assertGreater(profile.total_ram_gb, profile.available_ram_gb)


if __name__ == "__main__":
    unittest.main()
