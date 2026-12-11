import tempfile
import unittest
from pathlib import Path

from assistant.agent_mode import AgentEngine, AgentError, safe_calculate


class AgentModeTests(unittest.TestCase):
    def test_safe_calculator(self):
        self.assertEqual(safe_calculate("(2 + 3) * 4"), 20)
        with self.assertRaises(AgentError):
            safe_calculate("__import__('os').system('whoami')")

    def test_workspace_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = AgentEngine(folder, lambda prompt: '{"tool":"finish","args":{"answer":"ok"}}')
            with self.assertRaises(AgentError):
                engine._path("../outside.txt")

    def test_read_file_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "note.txt").write_text("hello", encoding="utf-8")
            engine = AgentEngine(folder, lambda prompt: '{"tool":"read_file","args":{"path":"note.txt"}}')
            self.assertEqual(engine._tool({"tool":"read_file","args":{"path":"note.txt"}}), "hello")

    def test_agent_finishes_after_tool_result(self):
        with tempfile.TemporaryDirectory() as folder:
            replies = iter([
                '{"tool":"calculate","args":{"expression":"6 * 7"}}',
                '{"tool":"finish","args":{"answer":"Ответ: 42"}}',
            ])
            engine = AgentEngine(folder, lambda prompt: next(replies))
            result = engine.run("Посчитай 6 * 7")
            self.assertEqual(result.answer, "Ответ: 42")
            self.assertEqual(len(result.steps), 2)

    def test_only_allowlisted_tools_are_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = AgentEngine(folder, lambda prompt: "")
            with self.assertRaises(AgentError):
                engine._tool({"tool":"run_shell","args":{"command":"whoami"}})


if __name__ == "__main__":
    unittest.main()
