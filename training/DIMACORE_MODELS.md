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


## Улучшения обучения (декабрь 2026)

- DimaCore 3.0 формирует словарь только по обучающей части корпуса: проверочные слова больше не просачиваются в словарь.
- DimaCore Transformer измеряет validation loss на фиксированных равномерно распределённых окнах, поэтому метрика воспроизводима для одного и того же чекпойнта и корпуса.
- Во время обучения Transformer сохраняется отдельный лучший чекпойнт: `brain/dimacore_transformer.best.pt` (для другого `--output` имя строится рядом с ним).
- По умолчанию включена ранняя остановка после 12 проверок без улучшения. Настройка: `--patience N`; значение `0` отключает раннюю остановку.
- Обычный чекпойнт `--output` продолжает сохраняться по `--save-every` и в конце обучения. Лучший чекпойнт не заменяет последний и не подключается автоматически к приложению.

Пример:
```bash
python train_dimacore_transformer.py --data training_data.txt --steps 3000 --patience 12
```


## Проверка качества Transformer

Добавлен диагностический скрипт `evaluate_dimacore.py`. Он загружает обученный
checkpoint, рассчитывает byte-level cross-entropy/perplexity на отдельном
тестовом тексте и генерирует ответы на переданные запросы:

```bash
python evaluate_dimacore.py --checkpoint brain/dimacore_transformer.best.pt --corpus evaluation_text.txt --prompt "Объясни, что такое рекурсия"
```

Для нескольких запросов повтори `--prompt`. Отчёт можно сохранить через
`--output evaluation/report.json`.

Тестовый корпус должен быть отделён от обучающего. Byte-level perplexity
нельзя напрямую сравнивать с метриками BPE-моделей, включая DeepSeek и Qwen.
Скрипт даёт воспроизводимую локальную диагностику одного checkpoint, но сам
по себе не подтверждает диалоговое качество и не заменяет ручную проверку
фактов, кода, следования инструкциям и устойчивости к ошибочным запросам.


## DimaCore Transformer 150K и подключение к чату

В приложении доступен отдельный пункт «DimaCore Transformer · 150K».
Он загружает только checkpoint `brain/dimacore_150k.pt`; при отсутствии
весов приложение сообщает, что модель ещё нужно обучить, и не подменяет её
случайными весами или Granite.

Фиксированная конфигурация: width=32, layers=11, heads=4, context=128.
С учётом tied token/output embeddings и SwiGLU это **151 104 обучаемых
параметра** — практически 150 тысяч. Число проверяется unit-тестом по
фактическим параметрам PyTorch-модели.

Обучение на корпусе UTF-8 (первичный запуск без `--resume`):

```powershell
python train_dimacore_transformer.py --data training_data.txt --output brain/dimacore_150k.pt --target-150k --steps 5000 --device cpu
```

Для продолжения именно этого запуска с тем же корпусом и checkpoint добавь
`--resume`. Не используй веса другой архитектуры: checkpoint должен соответствовать профилю 150K.
Перед подключением проверь лучший checkpoint `brain/dimacore_150k.best.pt`
на отдельном тестовом корпусе командой:

```powershell
python evaluate_dimacore.py --checkpoint brain/dimacore_150k.best.pt --corpus evaluation_text.txt --prompt "Объясни, что такое рекурсия"
```

DimaCore 150K остаётся экспериментальной моделью: число параметров само по
себе не гарантирует качество ответов. Для обучения нужен достаточно большой,
разнообразный и лицензированный корпус, а для оценки — отдельный тестовый
набор.
