import os
import re
import sys
from pathlib import Path


def clean_log_file(input_path: Path, output_path: Path, verbose: bool = False) -> None:
    """
    Очищает один лог-файл:
    - удаляет пустые строки
    - объединяет строку с временной меткой и следующий за ней текст, если они разделены переносом
    - сохраняет результат в output_path
    """
    # Регулярное выражение для временной метки
    timestamp_pattern = re.compile(r'^\[\d{2}:\d{2}:\d{2}\.\d{3}\]')

    cleaned_lines = []
    pending_timestamp = None  # хранит метку, если текст был на следующей строке

    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception as e:
        print(f"Ошибка чтения {input_path}: {e}")
        return

    i = 0
    while i < len(lines):
        line = lines[i].rstrip('\n\r')

        # Пропускаем пустые строки
        if not line.strip():
            i += 1
            continue

        match = timestamp_pattern.match(line)

        if match:
            timestamp = match.group()
            rest = line[len(timestamp):].strip()

            if rest:
                # Текст есть на той же строке
                cleaned_lines.append(line.strip())
                pending_timestamp = None
                i += 1
            else:
                # Текст отсутствует, запоминаем метку
                pending_timestamp = timestamp
                i += 1
                # Пропускаем возможные пустые строки
                while i < len(lines) and not lines[i].strip():
                    i += 1
                # Если есть следующая непустая строка
                if i < len(lines):
                    text_line = lines[i].strip()
                    # Проверяем, не начинается ли она с новой метки
                    if not timestamp_pattern.match(text_line):
                        cleaned_lines.append(
                            f"{pending_timestamp} {text_line}")
                        pending_timestamp = None
                        i += 1
                    else:
                        # Встретилась новая метка – предыдущую без текста пропускаем
                        pending_timestamp = None
                        # Не увеличиваем i, чтобы обработать новую метку
                else:
                    pending_timestamp = None
        else:
            # Строка без временной метки
            if pending_timestamp is not None:
                cleaned_lines.append(f"{pending_timestamp} {line.strip()}")
                pending_timestamp = None
            # Иначе игнорируем (мусорная строка)
            i += 1

    # Создаём выходной каталог, если его нет
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            for line in cleaned_lines:
                f.write(line + '\n')
        if verbose:
            print(
                f"Обработан: {input_path} -> {output_path} (строк: {len(cleaned_lines)})")
    except Exception as e:
        print(f"Ошибка записи {output_path}: {e}")


def process_directory(input_dir: str, output_dir: str, verbose: bool = False) -> None:
    """
    Рекурсивно обрабатывает все файлы в input_dir, сохраняя структуру в output_dir.
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)

    if not input_path.exists():
        print(f"Ошибка: входной каталог '{input_dir}' не существует")
        return

    # Счётчики
    total_files = 0
    processed_files = 0
    skipped_files = 0

    # Обходим все файлы рекурсивно
    for file_path in input_path.rglob('*'):
        if file_path.is_file():
            total_files += 1
            # Относительный путь внутри входного каталога
            rel_path = file_path.relative_to(input_path)
            output_file = output_path / rel_path

            # Обрабатываем только текстовые файлы (можно уточнить по расширению .txt или по содержимому)
            # По умолчанию пробуем обработать все файлы, при ошибке – пропускаем
            try:
                clean_log_file(file_path, output_file, verbose)
                processed_files += 1
            except Exception as e:
                print(f"Не удалось обработать {file_path}: {e}")
                skipped_files += 1

    print(f"\n--- Итог ---")
    print(f"Всего файлов найдено: {total_files}")
    print(f"Обработано успешно: {processed_files}")
    print(f"Пропущено (ошибки): {skipped_files}")
    print(f"Результаты сохранены в: {output_dir}")


def main():
    if len(sys.argv) < 3:
        print(
            "Использование: python clean_logs.py <входной_каталог> <выходной_каталог> [--verbose]")
        print("Пример: python clean_logs.py ./raw_logs ./cleaned_logs --verbose")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_dir = sys.argv[2]
    verbose = '--verbose' in sys.argv

    process_directory(input_dir, output_dir, verbose)


if __name__ == "__main__":
    main()
