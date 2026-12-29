#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RNS510Crc — точный клон RNS510Crc.exe (Remko Weijnen, 2010) на Python
плюс генератор файла CRC.16.

Алгоритм: CRC-16/XMODEM (poly 0x1021, init 0x0000, MSB-first, без
рефлексии и финального XOR) по ВСЕМУ файлу от нулевого байта —
точно как в оригинальном exe (функция CalcCRC по 0x11C28).

Формат CRC.16 (подтверждён по реальному файлу с диска RNS 510):
4 hex-символа CRC в нижнем регистре, без перевода строки и без имени
файла. Пример: 82d7  ->  байты 38 32 64 37.

Использование:
  python rns510crc.py FILE [FILE...]   # печать CRC + запись CRC.16 рядом
  python rns510crc.py FILE --verify    # сверить CRC.16 рядом с FILE
  python rns510crc.py FILE --no-crc16  # только печать/буфер, не писать файл
  python rns510crc.py FILE --out DIR   # писать CRC.16 в другой каталог
Опции:
  --upper     — hex в верхнем регистре (по умолчанию нижний, как в exe)
  --no-clip   — не копировать в буфер обмена (не на Windows не работает всё равно)
"""

import argparse
import os
import sys

# --- CRC-16/XMODEM: таблица 0x1021, init 0x0000 ----------------------------

def _build_table():
    table = []
    for i in range(256):
        crc = i << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
        table.append(crc)
    return table

_CRC_TABLE = _build_table()

def crc16_xmodem(data: bytes) -> int:
    crc = 0x0000
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC_TABLE[((crc >> 8) ^ b) & 0xFF]
    return crc

def crc16_of_file(path: str) -> int:
    crc = 0x0000
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            for b in chunk:
                crc = ((crc << 8) & 0xFFFF) ^ _CRC_TABLE[((crc >> 8) ^ b) & 0xFF]
    return crc

# --- буфер обмена, как в Delphi-оригинале -----------------------------------

def copy_to_clipboard(text: str) -> bool:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if not user32.OpenClipboard(0):
            return False
        try:
            user32.EmptyClipboard()
            buf = ctypes.create_string_buffer(text.encode('ascii'))
            handle = kernel32.GlobalAlloc(0x0002, len(buf))  # GMEM_MOVEABLE
            if not handle:
                return False
            ptr = kernel32.GlobalLock(handle)
            ctypes.memmove(ptr, buf, len(buf))
            kernel32.GlobalUnlock(handle)
            user32.SetClipboardData(1, handle)  # CF_TEXT
            return True
        finally:
            user32.CloseClipboard()
    except Exception:
        return False

# --- CRC.16 ------------------------------------------------------------------

def crc16_path_for(src: str, out_dir: str = None) -> str:
    d = out_dir if out_dir else os.path.dirname(os.path.abspath(src))
    return os.path.join(d, 'CRC.16')

def write_crc16(src: str, value: int, upper: bool = False, out_dir: str = None) -> str:
    """Формат: ровно 4 hex-символа, нижний регистр, без перевода строки."""
    path = crc16_path_for(src, out_dir)
    with open(path, 'wb') as f:
        f.write(('%04x' % value if not upper else '%04X' % value).encode('ascii'))
    return path

def verify_crc16(src: str, upper: bool = False):
    manifest = crc16_path_for(src)
    if not os.path.exists(manifest):
        print('No CRC.16 file next to %s' % src)
        return False
    with open(manifest, 'rb') as f:
        stored = f.read().decode('ascii', 'ignore').strip().lower()
    actual = '%04x' % crc16_of_file(src)
    if stored == actual:
        print('%s OK: CRC.16 = %s' % (os.path.basename(src), stored))
        return True
    print('%s MISMATCH: CRC.16 = %s, actual = %s' % (os.path.basename(src), stored, actual))
    return False

# --- main --------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description='VW/Seat/Skoda RNS 510 File Checksum Generator (clone of RNS510Crc.exe, c) 2010 Remko Weijnen)',
        add_help=True)
    parser.add_argument('files', nargs='*', help='файлы для подсчёта CRC')
    parser.add_argument('--verify', action='store_true',
                        help='сверить CRC.16 рядом с каждым файлом вместо пересчёта записи')
    parser.add_argument('--upper', action='store_true', help='верхний регистр hex')
    parser.add_argument('--no-crc16', action='store_true', help='не писать CRC.16')
    parser.add_argument('--out', metavar='DIR', help='каталог для CRC.16 (по умолчанию рядом с файлом)')
    parser.add_argument('--no-clip', action='store_true', help='не копировать в буфер обмена')
    args = parser.parse_args(argv)

    if not args.files:
        print('Give filename as parameter')
        return 1

    # --verify: сверка без записи
    if args.verify:
        ok = True
        for src in args.files:
            if not os.path.exists(src):
                print('File %s does not exist!' % src)
                ok = False
                continue
            if not verify_crc16(src):
                ok = False
        return 0 if ok else 1

    written = {}  # dir -> имя файла, для которого записан CRC.16
    for src in args.files:
        if not os.path.exists(src):
            print('File %s does not exist!' % src)
            return 1
        value = crc16_of_file(src)
        hexs = '%04x' % value if not args.upper else '%04X' % value
        print('The checksum is %s (and is copied into the clipboard)' % hexs)
        if not args.no_clip:
            copy_to_clipboard(hexs)
        if not args.no_crc16:
            d = os.path.dirname(os.path.abspath(src))
            if d in written:
                print('Note: CRC.16 holds one checksum; overwrite for %s (was for %s)'
                      % (os.path.basename(src), written[d]))
            path = write_crc16(src, value, args.upper, args.out)
            written[os.path.dirname(os.path.abspath(path))] = os.path.basename(src)
            print('CRC.16 written: %s' % path)
    return 0

if __name__ == '__main__':
    sys.exit(main())
