import os
import re
from datetime import datetime, timedelta


def parse_filename_datetime(filename):
    """
    Извлекает дату и время из имени файла вида serial_log_YYYYMMDD_HHMMSS.txt.
    Возвращает datetime, соответствующий началу записи файла.
    """
    match = re.search(r'(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', filename)
    if match:
        year, month, day, hour, minute, second = map(int, match.groups())
        return datetime(year, month, day, hour, minute, second)
    return None


def parse_line_datetime(line, file_start_dt):
    """
    Извлекает временную метку из строки лога [HH:MM:SS.mmm] и объединяет с датой из file_start_dt.
    Если полученное время оказывается раньше file_start_dt, добавляется один день (переход через полночь).
    Возвращает datetime или None, если метка не найдена.
    """
    match = re.search(r'\[(\d{2}):(\d{2}):(\d{2})\.(\d{3})\]', line)
    if not match:
        return None
    h, m, s, ms = map(int, match.groups())
    dt = file_start_dt.replace(
        hour=h, minute=m, second=s, microsecond=ms * 1000)
    if dt < file_start_dt:
        dt += timedelta(days=1)
    return dt


def detect_channel(line):
    """Определяет канал по команде Modbus."""
    if 'Modbusm(): >> 01 10 04 08 00 06' in line:
        if 'FA 2C' in line:
            return '12'
        elif '39 ED' in line:
            return '34'
        elif 'FE 2D' in line:
            return '56'
    return None


def update_stats(stats_dict, elapsed_ms):
    """Обновляет агрегатную статистику для одного типа событий."""
    stats_dict['count'] += 1
    stats_dict['total'] += elapsed_ms
    if elapsed_ms < stats_dict['min']:
        stats_dict['min'] = elapsed_ms
    if elapsed_ms > stats_dict['max']:
        stats_dict['max'] = elapsed_ms


def process_log_file(filepath, stats, current_op):
    """
    Обрабатывает один файл лога.
    stats: словарь с накопительной статистикой.
    current_op: текущая незавершённая операция (None или dict).
    Возвращает обновлённый current_op.
    """
    file_start_dt = parse_filename_datetime(os.path.basename(filepath))
    if file_start_dt is None:
        return current_op

    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            dt = parse_line_datetime(line, file_start_dt)
            if dt is None:
                continue

            channel = detect_channel(line)
            if channel:
                # Если есть незавершённая операция, она теряется (по структуре логов такого быть не должно)
                if current_op:
                    pass
                current_op = {
                    'channel': channel,
                    'start_dt': dt,
                    'stage': 0
                }
                continue

            if current_op is None:
                continue

            if 'opticsProcess: apply CONFIG successfull.' in line:
                if current_op['stage'] == 0:
                    current_op['stage'] = 1
                continue

            if 'opticsProcess: enter FROZE successfull.' in line:
                if current_op['stage'] == 1:
                    elapsed_ms = (
                        dt - current_op['start_dt']).total_seconds() * 1000
                    ch = current_op['channel']
                    update_stats(stats[ch]['success'], elapsed_ms)
                    current_op = None
                continue

            if 'opticsProcess: error at OSTAT__WORK_CONF_WRITE_WAIT!' in line:
                if current_op['stage'] == 0:
                    elapsed_ms = (
                        dt - current_op['start_dt']).total_seconds() * 1000
                    ch = current_op['channel']
                    update_stats(stats[ch]['fail_conf'], elapsed_ms)
                    current_op = None
                continue

            if 'opticsProcess: error at OSTAT__WORK_FROZE_WRITE_WAIT!' in line:
                if current_op['stage'] == 1:
                    elapsed_ms = (
                        dt - current_op['start_dt']).total_seconds() * 1000
                    ch = current_op['channel']
                    update_stats(stats[ch]['fail_froze'], elapsed_ms)
                    current_op = None
                continue

    return current_op


def process_log_directory(dir_path):
    """Обрабатывает все файлы serial_log_*.txt в каталоге в хронологическом порядке."""
    # Инициализация статистики
    stats = {}
    for ch in ('12', '34', '56'):
        stats[ch] = {
            'success': {'count': 0, 'total': 0.0, 'min': float('inf'), 'max': float('-inf')},
            'fail_conf': {'count': 0, 'total': 0.0, 'min': float('inf'), 'max': float('-inf')},
            'fail_froze': {'count': 0, 'total': 0.0, 'min': float('inf'), 'max': float('-inf')}
        }

    current_op = None

    files = [f for f in os.listdir(dir_path) if f.startswith(
        'serial_log_') and f.endswith('.txt')]
    files.sort()

    for filename in files:
        filepath = os.path.join(dir_path, filename)
        current_op = process_log_file(filepath, stats, current_op)

    if current_op:
        print(
            f"Предупреждение: незавершённая операция канала {current_op['channel']} в конце логов")

    return stats


def print_stats(stats):
    """Выводит отчёт по статистике."""
    for ch in ('12', '34', '56'):
        data = stats[ch]
        print(f"Канал {ch}:")
        # Успехи
        s = data['success']
        if s['count'] > 0:
            avg = s['total'] / s['count']
            print(
                f"  Успешных операций: {s['count']}, среднее: {avg:.2f} мс, мин: {s['min']:.2f} мс, макс: {s['max']:.2f} мс")
        else:
            print("  Успешных операций: 0")
        # Провалы на MEASURE_CONFIG
        fc = data['fail_conf']
        if fc['count'] > 0:
            avg = fc['total'] / fc['count']
            print(
                f"  Провалов на MEASURE_CONFIG: {fc['count']}, среднее: {avg:.2f} мс, мин: {fc['min']:.2f} мс, макс: {fc['max']:.2f} мс")
        else:
            print("  Провалов на MEASURE_CONFIG: 0")
        # Провалы на FROZE_ENTER
        ff = data['fail_froze']
        if ff['count'] > 0:
            avg = ff['total'] / ff['count']
            print(
                f"  Провалов на FROZE_ENTER: {ff['count']}, среднее: {avg:.2f} мс, мин: {ff['min']:.2f} мс, макс: {ff['max']:.2f} мс")
        else:
            print("  Провалов на FROZE_ENTER: 0")
        print()


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Использование: python script.py <путь_к_каталогу_с_логами>")
        sys.exit(1)
    dir_path = sys.argv[1]
    if not os.path.isdir(dir_path):
        print("Ошибка: указанный путь не является каталогом")
        sys.exit(1)

    stats = process_log_directory(dir_path)
    print_stats(stats)
