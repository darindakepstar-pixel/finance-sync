# Finance Sync — Prototype

Единая двуязычная сверка финансов **Амма + Ичэн** (RU ↔ 中文).

Прототип для внутренней координации бухгалтерии российской и китайской сторон.

## Возможности (v0.1)

- Парсит китайские **ОСВ** (科目余额表) и **балансы** (资产负债表)
- Строит единую сверку: поступления → расходы → неденежные активы → деньги на счетах
- Интерфейс на **русском и китайском** (переключатель в шапке)
- Подсвечивает важные моменты (авансы клиентов, курсовые разницы)
- У каждой цифры указан источник документа
- JSON API для дальнейшего развития

## Быстрый старт

```bash
# 1. Клонировать
git clone <ваш-репозиторий>
cd finance-sync

# 2. Создать окружение (рекомендуется)
python -m venv .venv

# Windows:
.venv\Scripts\activate

# macOS / Linux:
source .venv/bin/activate

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Запустить
uvicorn app.main:app --reload --port 8000
```

Открыть в браузере: **http://localhost:8000**

- Сверка (HTML): http://localhost:8000  
- JSON API: http://localhost:8000/api/reconciliation  
- Health: http://localhost:8000/health  

## Структура проекта

```
finance-sync/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI + роуты
│   └── reconciliation.py    # Логика единой сверки
├── parsers/
│   ├── __init__.py
│   └── chinese_reports.py   # Парсеры ОСВ / балансов
├── templates/
│   └── index.html           # Двуязычный UI
├── data/
│   └── samples/             # Примеры файлов (ОСВ + баланс Амма)
├── requirements.txt
└── README.md
```

## Что дальше

1. Загрузка файлов через UI
2. Supabase (auth + хранение документов)
3. Комментарии с автопереводом RU ↔ CN
4. Дашборд для руководства
5. Автоматический парсинг ОСВ Ичэна

## Технологии

- Python 3.10+
- FastAPI + Jinja2
- xlrd / openpyxl (чтение китайских Excel)
