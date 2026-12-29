#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flicrc.py — пересчёт CRC-16/XMODEM для FLI-контейнеров (Continental/K2L, RNS 510).

Заголовок контейнера (big-endian):
  0x00  AA 55 AA 55       магия
  0x04  u32               версия формата (0x02, 0x10, 0x11 ...)
  0x08  u32               длина payload (байты, начиная с 0x20)
  0x10  u32 BE            CRC-16/XMODEM по payload (значение в младших 16 битах,
                          фактически по смещению 0x12)  <-- пересчитывается
  0x14  u32               нули
  0x18  u32 LE            метаданные (у 0x02-файлов - полный размер файла-источника)
  0x1C  2 байта           у 0x02-файлов - "  " (пробелы)

CRC-16/XMODEM: poly 0x1021, init 0x0000, MSB-first, без рефлексии, без xor-out.
Считается по payload data[0x20 : 0x20+payload_len].

Использование:
  python flicrc.py FILE [FILE ...]          проверить (без записи)
  python flicrc.py FILE --fix               пересчитать и вписать в копию FILE_fixed.FLI
  python flicrc.py FILE --fix -i            пересчитать и вписать прямо в файл
  python flicrc.py FILE --whole             CRC по всему файлу (как RNS510Crc.exe Remko Weijnen)
"""

import sys
import struct
import argparse
from pathlib import Path

MAGIC = b"\xAA\x55\xAA\x55"
POLY = 0x1021

# Таблица CRC-16/XMODEM (256 слов), строится один раз.
_CRC_TABLE = []
for _b in range(256):
    _c = _b << 8
    for _ in range(8):
        _c = ((_c << 1) ^ POLY) & 0xFFFF if _c & 0x8000 else (_c << 1) & 0xFFFF
    _CRC_TABLE.append(_c)


def crc_xmodem(data: bytes, init: int = 0x0000) -> int:
    """Быстрый табличный CRC-16/XMODEM. Эквивалентен побитовому варианту Remko Weijnen."""
    crc = init
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC_TABLE[((crc >> 8) ^ b) & 0xFF]
    return crc


def parse_header(data: bytes) -> dict:
    if len(data) < 0x20:
        raise ValueError(f"файл короче заголовка ({len(data)} байт)")
    if data[:4] != MAGIC:
        raise ValueError("нет магии AA 55 AA 55 — это не FLI-контейнер")
    version = struct.unpack_from(">I", data, 0x04)[0]
    payload_len = struct.unpack_from(">I", data, 0x08)[0]
    stored_crc = struct.unpack_from(">I", data, 0x10)[0]
    meta_18 = struct.unpack_from("<I", data, 0x18)[0]
    return dict(version=version, payload_len=payload_len,
                stored_crc=stored_crc, meta_18=meta_18)


def process(path: Path, fix: bool, inplace: bool, whole: bool) -> int:
    data = path.read_bytes()
    try:
        hdr = parse_header(data)
    except ValueError as e:
        print(f"{path.name}: ОШИБКА: {e}")
        return 1

    avail = len(data) - 0x20
    plen = hdr["payload_len"]
    if plen > avail:
        print(f"{path.name}: предупреждение: payload_len {plen} (0x{plen:X}) больше файла "
              f"({avail} доступно) — CRC считаю по фактическому payload")
        plen = avail

    payload = data[0x20:0x20 + plen]
    calc_crc = crc_xmodem(payload)
    whole_crc = crc_xmodem(data)
    ok = calc_crc == hdr["stored_crc"]

    print(f"{path.name}:")
    print(f"  версия заголовка    : 0x{hdr['version']:08X}")
    print(f"  payload_len         : {plen} (0x{plen:X}) из {avail} доступных")
    print(f"  CRC в заголовке     : 0x{hdr['stored_crc']:04X}")
    print(f"  CRC по payload      : 0x{calc_crc:04X}  -> {'OK' if ok else 'НЕ СОВПАДАЕТ'}")
    if whole:
        print(f"  CRC по всему файлу  : 0x{whole_crc:04X}  (режим RNS510Crc.exe)")
    print(f"  поле 0x18 (LE u32)  : {hdr['meta_18']} (0x{hdr['meta_18']:08X})")

    if fix:
        if ok and not inplace:
            print(f"  CRC уже верный, запись не требуется")
            return 0
        out = data[:0x10] + struct.pack(">I", calc_crc) + data[0x14:]
        target = path if inplace else path.with_name(path.stem + "_fixed" + path.suffix)
        target.write_bytes(out)
        print(f"  в поле 0x10 вписано 0x{calc_crc:04X} -> {target.name}")
    return 0 if ok else 2


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Пересчёт CRC-16/XMODEM для FLI-контейнеров (поле 0x12 заголовка)")
    p.add_argument("files", nargs="+", type=Path, help="FLI-файлы")
    p.add_argument("--fix", action="store_true",
                   help="пересчитать CRC и вписать в поле 0x10 (по умолчанию — в копию *_fixed)")
    p.add_argument("-i", "--inplace", action="store_true",
                   help="писать прямо в исходный файл (только вместе с --fix)")
    p.add_argument("--whole", action="store_true",
                   help="дополнительно показать CRC по всему файлу (сверка с RNS510Crc.exe)")
    args = p.parse_args(argv)

    rc = 0
    for f in args.files:
        if not f.is_file():
            print(f"{f}: файл не найден")
            rc = 1
            continue
        rc |= process(f, args.fix, args.inplace, args.whole)
    return rc


if __name__ == "__main__":
    sys.exit(main())
