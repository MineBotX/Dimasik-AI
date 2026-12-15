# Локальные веса DimaCore

В этот каталог нужно поместить обученный checkpoint универсальной модели DimaCore Transformer:

`brain/dimacore_150k.pt`

Именно этот файл загружает пункт **DimaCore Transformer · 150K** в интерфейсе приложения. Путь задаётся в `assistant/dimacore_chat.py`; если каталога нет, приложение создаёт его автоматически.

Checkpoint должен быть обучен для фиксированной конфигурации 150K. Команда для создания такого файла из корня проекта:

```powershell
python train_dimacore_transformer.py --data training_data.txt --output brain/dimacore_150k.pt --target-150k --steps 5000
```

Конфигурация: width=32, layers=11, heads=4, context=128; фактический размер — 151 104 обучаемых параметров. Не переименовывай в этот файл checkpoint другой архитектуры или конфигурации. Сам бинарный checkpoint не хранится в Git: положи свой локально обученный файл в этот каталог.