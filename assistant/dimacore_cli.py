"""Интерактивная консоль DimaCore 3.0.

Запуск из корня репозитория:
    python -m assistant.dimacore_cli
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from .brain import CORE_VERSION, DimaCore
    from .dimacore_memory import get_memory_profile
except ImportError:  # запуск файла напрямую
    from brain import CORE_VERSION, DimaCore
    from dimacore_memory import get_memory_profile


class Console:
    def __init__(self, model_path=None, *, color=True, max_tokens=56, temperature=0.72, top_k=40):
        self.brain = DimaCore(model_path) if model_path else DimaCore()
        self.color = color and sys.stdout.isatty()
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.top_k = top_k
        self.history: list[tuple[str, str]] = []

    def paint(self, value: str, code: str) -> str:
        return f"\033[{code}m{value}\033[0m" if self.color else value

    def banner(self):
        print(self.paint("╭──────────────────────────────────────────────╮", "36"))
        print(self.paint(f"│              D I M A C O R E  {CORE_VERSION:<8}       │", "1;36"))
        print(self.paint("│       локальное экспериментальное ядро       │", "36"))
        print(self.paint("╰──────────────────────────────────────────────╯", "36"))
        self.status()
        print("Напиши сообщение или введи /help для списка команд. /exit — выход.\n")

    def status(self):
        profile = get_memory_profile()
        print(
            f"ОЗУ: {profile.total_ram_gb:.1f} ГБ всего, "
            f"{profile.available_ram_gb:.1f} ГБ свободно · "
            f"профиль DimaCore: {profile.tier} "
            f"(width={profile.width}, layers={profile.layers}, "
            f"context={profile.context})"
        )
        if self.brain.ready:
            dim = self.brain.params["embeddings"].shape[1]
            print(self.paint(
                f"● Модель загружена · словарь: {len(self.brain.vocab)} · embedding: {dim} · {self.brain.model_path}",
                "32",
            ))
        else:
            print(self.paint("○ Веса модели не найдены или не загружены.", "33"))
            if self.brain.load_error:
                print(self.paint("  Причина: " + self.brain.load_error, "31"))
            print("  Обучите модель: python train_brain.py")

    def help(self):
        print("""Команды DimaCore 3.0:
  /help             показать эту справку
  /status           состояние модели и параметры
  /ram              показать текущий профиль ОЗУ
  /clear            очистить историю текущего диалога
  /reload           повторно загрузить файл весов
  /temp ЧИСЛО       температура генерации, например /temp 0.7
  /tokens ЧИСЛО     лимит новых токенов (1–128)
  /topk ЧИСЛО       размер top-k (1–размер словаря)
  /save [ФАЙЛ]      сохранить историю в текстовый файл
  /exit             завершить работу

Обычный текст отправляется в локальную модель. Интернет для генерации не нужен.
DimaCore — небольшое экспериментальное ядро; качество зависит от обучающих данных.""")
    
    def context_prompt(self, user_text: str) -> str:
        recent = self.history[-6:]
        parts = []
        for role, text in recent:
            parts.append(("Пользователь: " if role == "user" else "DimaCore: ") + text)
        parts.append("Пользователь: " + user_text)
        parts.append("DimaCore:")
        return "\n".join(parts)

    def save_history(self, target: str):
        path = Path(target).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for role, text in self.history:
            lines.append(("Вы: " if role == "user" else "DimaCore: ") + text)
        path.write_text("\n\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        print(self.paint(f"История сохранена: {path.resolve()}", "32"))

    def command(self, raw: str) -> bool:
        name, _, arg = raw.partition(" ")
        arg = arg.strip()
        if name in ("/exit", "/quit"):
            return False
        if name == "/help":
            self.help()
        elif name == "/status":
            self.status()
            print(f"Параметры: temperature={self.temperature:.2f}, top_k={self.top_k}, max_tokens={self.max_tokens}")
        elif name == "/ram":
            profile = get_memory_profile()
            print("Профиль памяти:")
            for key, value in profile.to_dict().items():
                print(f"  {key}: {value}")
        elif name == "/clear":
            self.history.clear()
            print(self.paint("История очищена.", "32"))
        elif name == "/reload":
            self.brain._load()
            self.status()
        elif name in ("/temp", "/tokens", "/topk"):
            try:
                value = float(arg) if name == "/temp" else int(arg)
                if name == "/temp":
                    if not 0.1 <= value <= 2.0:
                        raise ValueError("Допустимый диапазон температуры: 0.1–2.0")
                    self.temperature = value
                elif name == "/tokens":
                    if not 1 <= value <= 128:
                        raise ValueError("Лимит токенов должен быть от 1 до 128")
                    self.max_tokens = value
                else:
                    if not 1 <= value <= max(1, len(self.brain.vocab)):
                        raise ValueError("top-k должен быть в диапазоне от 1 до размера словаря")
                    self.top_k = value
                print(self.paint("Параметр обновлён.", "32"))
            except ValueError as exc:
                print(self.paint(f"Ошибка: {exc}", "31"))
        elif name == "/save":
            self.save_history(arg or "brain/dimacore-session.txt")
        else:
            print(self.paint("Неизвестная команда. Введи /help.", "33"))
        return True

    def run(self):
        self.banner()
        while True:
            try:
                raw = input(self.paint("Ты › ", "1;34")).strip()
            except (EOFError, KeyboardInterrupt):
                print("\nЗавершение DimaCore.")
                break
            if not raw:
                continue
            if raw.startswith("/"):
                if not self.command(raw):
                    break
                continue
            if not self.brain.ready:
                print(self.paint("Модель не загружена. Сначала обучи её командой: python train_brain.py", "33"))
                continue
            prompt = self.context_prompt(raw)
            try:
                answer = self.brain.answer(
                    prompt,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    top_k=self.top_k,
                )
            except Exception as exc:
                print(self.paint(f"Ошибка генерации: {type(exc).__name__}: {exc}", "31"))
                continue
            print(self.paint("DimaCore › ", "1;32") + answer + "\n")
            self.history.extend((("user", raw), ("assistant", answer)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Консоль DimaCore 3.0")
    parser.add_argument("--model", type=Path, help="путь к файлу весов .npz")
    parser.add_argument("--tokens", type=int, default=56, help="максимум новых токенов (1–128)")
    parser.add_argument("--temperature", type=float, default=0.72, help="температура генерации (0.1–2.0)")
    parser.add_argument("--top-k", type=int, default=40, help="ограничение кандидатов top-k")
    parser.add_argument("--no-color", action="store_true", help="отключить цветной вывод")
    args = parser.parse_args(argv)
    if not 1 <= args.tokens <= 128:
        parser.error("--tokens должен быть от 1 до 128")
    if not 0.1 <= args.temperature <= 2.0:
        parser.error("--temperature должен быть от 0.1 до 2.0")
    if args.top_k < 1:
        parser.error("--top-k должен быть не меньше 1")
    Console(
        args.model,
        color=not args.no_color,
        max_tokens=args.tokens,
        temperature=args.temperature,
        top_k=args.top_k,
    ).run()


if __name__ == "__main__":
    main()
