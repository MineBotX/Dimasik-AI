# DimaCore Code и DimaCore Pictures

## DimaCore Code
Отдельный checkpoint языкового Transformer для задач программирования:
- веса: `brain/dimacore_code.pt`;
- корпус: `training/code_corpus.txt`;
- запуск обучения: `python train_dimacore_code.py --steps 3000`;
- продолжение: добавить `--resume`.

Скрипт использует архитектуру из `assistant/dimacore_transformer.py`, но сохраняет
веса отдельно от универсального Transformer. Начальный корпус — только
демонстрационный seed; перед практическим использованием его необходимо
существенно расширить лицензированным кодом, документацией, тестами и
парными инструкциями. Наличие checkpoint не гарантирует качество кода.
Необученные веса не следует выдавать за рабочую модель.

## DimaCore Pictures
Единый интерфейс генерации изображений:
- модуль: `assistant/dimacore_pictures.py`;
- нейросетевой движок: локальная Stable Diffusion 1.5 GGUF через
  `assistant/image_generator.py`;
- fallback: процедурный SVG через `assistant/native_illustrator.py`.

Это первая интеграционная версия DimaCore Pictures. Она не содержит отдельного
самостоятельно обученного diffusion checkpoint: для нейросетевой генерации
используются веса Stable Diffusion. Собственное обучение diffusion-модели
требует отдельного большого набора изображений с лицензиями, GPU и
специализированного процесса обучения (обычно fine-tuning/LoRA).
