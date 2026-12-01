"""Локальный математический движок DimaCore на SymPy.

Принимает только безопасное подмножество математического AST: без eval/exec,
доступа к атрибутам, индексам, файлам и произвольным вызовам.
"""
from __future__ import annotations

import ast
import re
from typing import Any

import sympy as sp

_ALLOWED_NAMES = {
    "x": sp.Symbol("x"), "y": sp.Symbol("y"), "z": sp.Symbol("z"),
    "a": sp.Symbol("a"), "b": sp.Symbol("b"), "c": sp.Symbol("c"),
    "n": sp.Symbol("n"), "pi": sp.pi, "e": sp.E,
}
_ALLOWED_FUNCTIONS = {
    "sqrt": sp.sqrt, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
    "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
    "log": sp.log, "ln": sp.log, "exp": sp.exp, "abs": sp.Abs,
}
_ALLOWED_BINARY = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b,
    ast.Mod: lambda a, b: sp.Mod(a, b),
}
_ALLOWED_UNARY = {ast.UAdd: lambda x: x, ast.USub: lambda x: -x}


class MathInputError(ValueError):
    """Запрос не входит в поддерживаемое безопасное математическое подмножество."""


def _convert(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _convert(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        if isinstance(node.value, float) and not sp.Float(node.value).is_finite:
            raise MathInputError("Число должно быть конечным.")
        return sp.Integer(node.value) if isinstance(node.value, int) else sp.Rational(str(node.value))
    if isinstance(node, ast.Name) and node.id in _ALLOWED_NAMES:
        return _ALLOWED_NAMES[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINARY:
        left, right = _convert(node.left), _convert(node.right)
        if isinstance(node.op, ast.Pow) and right.is_number and abs(float(right)) > 100:
            raise MathInputError("Слишком большая степень.")
        return _ALLOWED_BINARY[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY:
        return _ALLOWED_UNARY[type(node.op)](_convert(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        function = _ALLOWED_FUNCTIONS.get(node.func.id)
        if function is None or node.keywords or len(node.args) != 1:
            raise MathInputError("Эта математическая функция не поддерживается.")
        return function(_convert(node.args[0]))
    raise MathInputError("В выражении есть неподдерживаемая или небезопасная конструкция.")


def parse_expression(source: str):
    source = source.strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    source = source.replace(",", ".")
    if not source or len(source) > 240:
        raise MathInputError("Пустое или слишком длинное выражение.")
    if not re.fullmatch(r"[0-9a-zA-Z_+\-*/().,%\s*]+", source):
        raise MathInputError("Используй числа, x/y/z, скобки и математические знаки.")
    try:
        return _convert(ast.parse(source, mode="eval"))
    except (SyntaxError, ZeroDivisionError, TypeError, ValueError) as exc:
        if isinstance(exc, MathInputError):
            raise
        raise MathInputError("Не удалось разобрать математическое выражение.") from exc


def _clean_prompt(prompt: str) -> str:
    value = str(prompt).strip()
    value = re.sub(
        r"^(?:димасик[\s,:-]*)?(?:пожалуйста\s+)?"
        r"(?:реши|решить|вычисли|посчитай|рассчитай|упрости|"
        r"разложи|найди решение|решение уравнения|уравнение|сколько будет)\s*",
        "", value, flags=re.IGNORECASE,
    )
    value = re.sub(r"[?؟]+$", "", value).strip()
    value = re.sub(r"\s+", "", value)
    return value


def is_math_request(prompt: str) -> bool:
    value = str(prompt).strip().lower()
    prefixes = (
        "реши ", "решить ", "вычисли ", "посчитай ", "рассчитай ",
        "упрости ", "разложи ", "найди решение ", "решение уравнения ",
        "уравнение ", "сколько будет ",
    )
    if value.startswith(prefixes):
        return True
    # Short arithmetic-only prompts such as "125 * (8 + 2)".
    compact = value.replace(" ", "")
    return bool(
        len(compact) <= 100
        and re.fullmatch(r"[0-9().,+\-*/^×÷%]+", compact)
        and re.search(r"[+\-*/^×÷%]", compact)
    )


def solve_math(prompt: str) -> str:
    """Решает числовые выражения и уравнения, возвращает проверяемый ответ."""
    source = _clean_prompt(prompt)
    if not source:
        raise MathInputError("Напиши выражение или уравнение, например: реши 2x + 5 = 17.")
    try:
        if source.count("=") == 1:
            left_text, right_text = source.split("=", 1)
            left, right = parse_expression(left_text), parse_expression(right_text)
            equation = sp.Eq(left, right)
            symbols = sorted(equation.free_symbols, key=lambda item: item.name)
            if not symbols:
                result = sp.simplify(left - right)
                return "Проверка равенства: " + ("верно." if result == 0 else "неверно.")
            if len(symbols) > 3:
                raise MathInputError("Пока поддерживаю уравнения максимум с тремя переменными.")
            solutions = sp.solve(equation, symbols, dict=True)
            if not solutions:
                return "Решений не найдено."
            if len(solutions) == 1 and len(symbols) == 1:
                variable = symbols[0]
                value = solutions[0].get(variable)
                answer = f"{variable} = {sp.sstr(value)}"
                check = sp.simplify((left - right).subs(variable, value))
                return (
                    f"Решение:\n{sp.sstr(left)} = {sp.sstr(right)}\n"
                    f"Переносим всё в левую часть: {sp.sstr(sp.expand(left-right))} = 0\n"
                    f"Ответ: {answer}\nПроверка: подстановка даёт {sp.sstr(check)}."
                )
            rendered = "; ".join(
                ", ".join(f"{key} = {sp.sstr(value)}" for key, value in item.items())
                for item in solutions
            )
            return f"Найденные решения: {rendered}"
        if "=" in source:
            raise MathInputError("Для одного уравнения используй один знак '='.")
        expression = parse_expression(source)
        simplified = sp.simplify(expression)
        if simplified.is_number:
            exact = sp.sstr(simplified)
            approx = sp.N(simplified, 12)
            if simplified.is_Integer or simplified.is_Rational:
                return f"Решение: {exact}"
            return f"Точный ответ: {exact}\nПриблизительно: {sp.sstr(approx)}"
        factored = sp.factor(simplified)
        if factored != simplified:
            return f"Упрощённое выражение: {sp.sstr(simplified)}\nРазложение на множители: {sp.sstr(factored)}"
        return f"Результат: {sp.sstr(simplified)}"
    except MathInputError:
        raise
    except (sp.SympifyError, ValueError, TypeError, ZeroDivisionError, NotImplementedError) as exc:
        raise MathInputError("Не удалось решить это выражение. Проверь запись и попробуй ещё раз.") from exc
