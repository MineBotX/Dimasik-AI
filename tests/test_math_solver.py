import unittest

from assistant.math_solver import MathInputError, is_math_request, solve_math


class LocalMathSolverTests(unittest.TestCase):
    def test_arithmetic_precedence(self):
        self.assertEqual(solve_math("посчитай 2 + 3 * 4"), "Решение: 14")

    def test_fraction_is_exact(self):
        self.assertEqual(solve_math("вычисли 1 / 3"), "Решение: 1/3")

    def test_power_and_parentheses(self):
        self.assertEqual(solve_math("реши (2 + 3)^2"), "Решение: 25")

    def test_linear_equation_with_check(self):
        result = solve_math("реши 2*x + 5 = 17")
        self.assertIn("x = 6", result)
        self.assertIn("Проверка", result)

    def test_quadratic_equation(self):
        result = solve_math("реши x^2 - 5*x + 6 = 0")
        self.assertIn("x = 2", result)
        self.assertIn("x = 3", result)

    def test_simplifies_expression(self):
        self.assertIn("5*x", solve_math("упрости 2*x + 3*x"))

    def test_rejects_python_execution(self):
        with self.assertRaises(MathInputError):
            solve_math("вычисли __import__('os').system('whoami')")

    def test_detection(self):
        self.assertTrue(is_math_request("реши x + 3 = 9"))
        self.assertTrue(is_math_request("125 * (8 + 2)"))
        self.assertFalse(is_math_request("как дела?"))


if __name__ == "__main__":
    unittest.main()
