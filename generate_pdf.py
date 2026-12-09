"""Интерактивная генерация чеков из CSV и JSON."""

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from itertools import count
import json
import os
from pathlib import Path
import re
import subprocess
import sys


PROJECT = Path(__file__).resolve().parent
FIELDS = {"invoice_id", "product", "price", "qty"}
CENT = Decimal("0.01")


def list_files(directory, extensions):
    if not directory.is_dir():
        raise ValueError(f"Не найдена папка {directory.name}/.")
    return sorted(
        (path for path in directory.iterdir()
         if path.is_file() and path.suffix.lower() in extensions),
        key=lambda path: path.name.casefold(),
    )


def print_menu(title, labels):
    print(f"\n{title}")
    for number, label in enumerate(labels, 1):
        print(f"  {number}. {label}")


def choose(prompt, options, *, allow_value=False):
    while True:
        answer = input(f"{prompt}: ").strip()
        if allow_value and not answer.startswith("#") and answer in options:
            return answer
        if allow_value:
            answer = answer.removeprefix("#")
        if answer.isascii() and answer.isdecimal() and len(answer) <= len(str(len(options))):
            number = int(answer)
            if 1 <= number <= len(options):
                return options[number - 1]
        print(f"Неверный ввод. Выберите номер от 1 до {len(options)}.")


def load_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix.lower() == ".csv":
            header = stream.readline()
            stream.seek(0)
            delimiter = ";" if ";" in header else ","
            reader = csv.DictReader(stream, delimiter=delimiter, strict=True)
            if not FIELDS.issubset(reader.fieldnames or ()):
                raise ValueError("В CSV нужны колонки invoice_id, product, price, qty.")
            return list(reader)
        rows = json.load(stream, parse_float=Decimal)
        if not isinstance(rows, list):
            raise ValueError("JSON должен содержать массив строк чеков.")
        return rows


def load_invoices(path):
    invoices = {}
    for number, row in enumerate(load_rows(path), 1):
        if not isinstance(row, dict) or not FIELDS.issubset(row) or None in row:
            raise ValueError(f"Запись {number}: нужны поля invoice_id, product, price, qty.")
        invoice_id = row["invoice_id"]
        product = row["product"]
        if type(invoice_id) not in (str, int) or not str(invoice_id).strip():
            raise ValueError(f"Запись {number}: укажите invoice_id строкой или целым числом.")
        if not isinstance(product, str) or not product.strip():
            raise ValueError(f"Запись {number}: укажите название товара.")
        try:
            price = Decimal(str(row["price"]).replace(",", "."))
            qty = Decimal(str(row["qty"]))
            if not price.is_finite() or price < 0 or not qty.is_finite() or qty < 1:
                raise InvalidOperation
            if qty != qty.to_integral_value():
                raise InvalidOperation
            price = price.quantize(CENT, rounding=ROUND_HALF_UP)
            line_total = price * qty
        except InvalidOperation as error:
            raise ValueError(
                f"Запись {number}: цена должна быть неотрицательной, количество — целым и больше нуля."
            ) from error
        invoices.setdefault(str(invoice_id).strip(), []).append({
            "product": product.strip(), "price": price, "qty": int(qty), "line_total": line_total,
        })
    if not invoices:
        raise ValueError(f"В файле {path.name} нет чеков.")
    return invoices


def money(value):
    return f"{value:,.2f}".replace(",", "\u00a0").replace(".", ",")


def render_html(template_path, invoice_id, items):
    try:
        from jinja2 import FileSystemLoader, StrictUndefined, TemplateError
        from jinja2.sandbox import SandboxedEnvironment
    except ImportError as error:
        raise ValueError("Установите зависимости: python -m pip install -r requirements.txt") from error
    environment = SandboxedEnvironment(
        loader=FileSystemLoader(template_path.parent), autoescape=True, undefined=StrictUndefined,
    )
    try:
        template = environment.get_template(template_path.name)
        return template.render(
            invoice_id=invoice_id,
            items=[{**item, "price": money(item["price"]),
                    "line_total": money(item["line_total"])} for item in items],
            total=money(sum(item["line_total"] for item in items)),
        )
    except TemplateError as error:
        raise ValueError(f"Ошибка в шаблоне {template_path.name}: {error}") from error


def make_pdf(html, base_url, weasyprint_exe=None):
    if weasyprint_exe is not None:
        result = subprocess.run(
            [str(weasyprint_exe.resolve()), "--encoding", "utf-8", "--base-url", base_url, "-", "-"],
            input=html.encode("utf-8"), stdout=subprocess.PIPE, check=True,
        )
        return result.stdout
    try:
        from weasyprint import HTML
        from weasyprint.text.fonts import FontConfiguration
    except ImportError as error:
        raise ValueError("Установите зависимости: python -m pip install -r requirements.txt") from error
    except OSError as error:
        raise ValueError(f"WeasyPrint не смог загрузить системные библиотеки. См. README. {error}") from error
    return HTML(string=html, base_url=base_url).write_pdf(font_config=FontConfiguration())


def save_pdf(pdf, output_dir, invoice_id, template_name):
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("WeasyPrint не вернул корректный PDF.")
    safe_id = re.sub(r"[^\w-]+", "-", invoice_id).strip("-")[:60] or "check"
    safe_template = re.sub(r"[^\w-]+", "-", template_name).strip("-")[:60] or "template"
    output_dir.mkdir(parents=True, exist_ok=True)
    for number in count(1):
        suffix = f"-{number}" if number > 1 else ""
        path = output_dir / f"invoice-{safe_id}-{safe_template}{suffix}.pdf"
        try:
            stream = path.open("xb")
        except FileExistsError:
            continue
        with stream:
            stream.write(pdf)
        return path


def open_pdf(path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.run([opener, str(path)], check=True)


def main(argv=None, project=PROJECT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="Сохранить PDF без открытия.")
    parser.add_argument("--weasyprint-exe", type=Path,
                        help="Путь к автономному WeasyPrint на Windows.")
    args = parser.parse_args(argv)
    try:
        files = list_files(project / "data", {".csv", ".json"})
        templates = list_files(project / "templates", {".html", ".htm"})
        if not files or not templates:
            raise ValueError("Добавьте CSV или JSON в data/ и HTML-шаблон в templates/.")
        print_menu("Файлы с данными", [path.name for path in files])
        print_menu("Шаблоны", [path.name for path in templates])
        data_path = choose("Номер файла", files)
        template_path = choose("Номер шаблона", templates)
        invoices = load_invoices(data_path)
        invoice_ids = list(invoices)
        print_menu(f"Чеки в {data_path.name}", invoice_ids)
        invoice_id = choose("Введите invoice ID или номер строки с #", invoice_ids, allow_value=True)
        html = render_html(template_path, invoice_id, invoices[invoice_id])
        base_url = template_path.parent.resolve().as_uri() + "/"
        pdf = make_pdf(html, base_url, args.weasyprint_exe)
        destination = save_pdf(pdf, project / "output", invoice_id, template_path.stem)
    except (EOFError, KeyboardInterrupt):
        print("\nГенерация отменена.")
        return 130
    except (ValueError, OSError, csv.Error, subprocess.CalledProcessError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    print(f"\nPDF сохранён: {destination}")
    if not args.no_open:
        try:
            open_pdf(destination)
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"PDF сохранён, но открыть его автоматически не удалось: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
