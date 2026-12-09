# PDF-генератор чеков

Интерактивный Python-скрипт для Windows и macOS. Выбираешь файл с данными,
HTML-шаблон и номер чека. WeasyPrint сохраняет PDF в `output/`, после чего
скрипт открывает его в программе просмотра по умолчанию.

## Установка

На Windows для Python-версии WeasyPrint нужны библиотеки Pango. Установи
[MSYS2](https://www.msys2.org/) и выполни в терминале **MSYS2 UCRT64**:

```bash
pacman -S mingw-w64-ucrt-x86_64-pango
```

Затем открой PowerShell в папке проекта. Пример для обычного CPython 3.13:

```powershell
py -3.13 -m venv .venv
$env:WEASYPRINT_DLL_DIRECTORIES = 'C:\msys64\ucrt64\bin'
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\generate_pdf.py
```

Укажи свой путь к MSYS2, если он установлен в другой папке.

Как вариант, скачай Windows-сборку из [релизов WeasyPrint](https://github.com/Kozea/WeasyPrint/releases)
и распакуй её. Достаточно установить Jinja2 в окружение и передать путь к
исполняемому файлу:

```powershell
.\.venv\Scripts\python.exe -m pip install "Jinja2>=3.1.6,<4"
.\.venv\Scripts\python.exe .\generate_pdf.py --weasyprint-exe "C:\tools\weasyprint\weasyprint.exe"
```

На macOS с Homebrew:

```bash
brew install pango libffi
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
python generate_pdf.py
```

Другие варианты установки описаны в [документации WeasyPrint](https://doc.courtbouillon.org/weasyprint/latest/first_steps.html).

## Данные и шаблоны

- `data/` содержит два CSV и пример JSON. Поля: `invoice_id`, `product`, `price`, `qty`.
  Одинаковые ID объединяют позиции в один чек. CSV допускает запятую или точку
  с запятой в качестве разделителя. JSON содержит массив объектов с теми же полями.
  Кодировка файлов — UTF-8, в том числе с BOM.
- `templates/` содержит табличный шаблон A4 и компактный A5.
  В Jinja2 доступны `{{ invoice_id }}`, `{{ total }}` и список `items`.
  У позиции есть `product`, `price`, `qty` и `line_total`. Цены и суммы
  рассчитываются через Decimal и отображаются в рублях.
- `assets/fonts/` содержит DejaVu Sans для кириллицы и лицензию шрифта.
- `output/` создаётся при сохранении. Повторная генерация добавляет к имени
  файла порядковый суффикс. Опция `--no-open` пропускает открытие PDF.

Для проверки выбери `coffee.csv` и `invoice.html`. Введи `CF-002` или
`#2` в списке чеков. В PDF должно быть три позиции с итогом **451,00 ₽**.
