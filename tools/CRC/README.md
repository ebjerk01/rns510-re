# FLI / RNS 510 CRC Utilities

Two Python utilities for working with Volkswagen RNS 510 firmware files:

| Utility | Purpose |
|---|---|
| `flicrc.py` | Verify and recompute the CRC stored in the FLI file header |
| `rns510crc.py` | Faithful Python clone of `RNS510Crc.exe` (Remko Weijnen, 2010) + CRC.16 manifest generator |

Both use the same algorithm — CRC-16/XMODEM — but differ in the data range and
in where the result is stored.

---

## 1. The algorithm: CRC-16/XMODEM

Both utilities compute CRC-16/XMODEM:

- Polynomial: **0x1021** (CRC-CCITT, normal / MSB-first order)
- Initial value: **0x0000**
- No input reflection, no output reflection, no final XOR

Bit-by-bit definition:

```
crc = 0x0000
for each byte b in data:
    crc ^= (b << 8)
    repeat 8 times:
        if crc & 0x8000:
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF
        else:
            crc = (crc << 1) & 0xFFFF
result = crc
```

Both tools use a table-driven implementation (256-entry table generated once),
so even the 884 KB GATEWAY image is processed instantly.

---

## 2. FLI file header format

Established empirically from six files (versions 0x02, 0x10, 0x11):

| Offset | Size | Contents |
|---|---|---|
| `0x00` | 4 | Magic `AA 55 AA 55` |
| `0x01` | 1 | Version byte: `0x02` (PQ/SK tables), `0x10` (GWBOOTL), `0x11` (GATEWAY) |
| `0x08`–`0x0F` | 8 | Payload size (GATEWAY: 0x6FFE0 = 458 752 = file size − 32) |
| `0x10` | 4 | **CRC over the payload, big-endian u32** (only the low 16 bits are meaningful, stored at `0x12–0x13`) |
| `0x18` | 8 | Unknown / still undecoded field |
| `0x20` | … | Start of payload |

### flicrc.py — usage

```
python flicrc.py FILE [FILE...]   # verify: header CRC vs recomputed payload CRC
python flicrc.py FILE --fix       # recompute and write into a *_fixed copy
python flicrc.py FILE --fix -i    # write directly into the file
python flicrc.py FILE --whole     # CRC over the whole file (RNS510Crc.exe mode)
```

The utility checks the magic, reads the version and payload size. If
`payload_len` exceeds the actual file size (e.g. truncated tables), it warns
and computes over the available bytes.

### Verification (flicrc.py)

Header CRC matched the recomputed payload CRC on all five files with headers:

| File | Header CRC | Recomputed | Whole-file CRC (RNS510Crc.exe mode) |
|---|---|---|---|
| GATEWAY.FLI | 0x43AD | 0x43AD ✔ | 0x04D0 |
| GWBOOTL.FLI | 0x973D | 0x973D ✔ | 0xB78E |
| PQTABLE.FLI | 0xCF99 | 0xCF99 ✔ | 0x2C29 |
| SKTABLE.FLI | 0x705B | 0x705B ✔ | 0x9CBA |
| T5PQTBL.FLI | 0xFCE7 | 0xFCE7 ✔ | 0xFD9E |

Patch test: after corrupting one byte the mismatch is detected, `--fix` touches
only the 2 CRC bytes at `0x12–0x13` and never modifies the payload.

---

## 3. rns510crc.py — clone of RNS510Crc.exe

### Provenance

The original `RNS510Crc.exe` (Delphi console application, ~100 KB, PE32) was
disassembled. It prints:

```
VW/Seat/Skoda RNS 510 File Checksum Generator (c) 2010 Remko Weijnen
www.remkoweijnen.nl
```

The Python clone reproduces the original byte-for-byte in behavior:

- **Algorithm** — exact port of the CRC function at `0x11C28`: a bitwise
  CRC-16 whose polynomial and init values are read from `.DATA`
  (`0x413398` = 0x1021, `0x41339C` = 0x0000);
- **Data range** — the CRC is computed over the **entire file starting from
  byte 0**, with no header skip. The disassembly contains no `Seek(+0x20)`;
  confirmed by running the original: `RNS510Crc.exe GATEWAY.FLI` → `04d0`,
  and the clone produces the same value;
- **Messages** — verbatim from the exe: `Give filename as parameter` (when
  the argument count ≠ 1, exit code 1), `File %s does not exist!` (exit
  code 1), `The checksum is %s (and is copied into the clipboard)`;
- **Output format** — 4 lowercase hex digits (`IntToHex(x, 4)`);
- **Clipboard** — on Windows the hex value is copied via WinAPI
  (`OpenClipboard` / `SetClipboardData`, CF_TEXT), like the Delphi original;
  on other platforms this step is silently skipped.

### Usage

```
python rns510crc.py GATEWAY.FLI
→ The checksum is 04d0 (and is copied into the clipboard)
→ CRC.16 written: ...\CRC.16
```

By default, each run prints the checksum, copies it to the clipboard
(Windows) and writes/updates a `CRC.16` file next to the processed file.

### Additional modes

```
--verify FILE      # compare the adjacent CRC.16 with the actual file CRC
--upper            # uppercase hex (default is lowercase, matching the original)
--no-crc16         # compute only, do not write the manifest
--out DIR          # write CRC.16 into another directory
```

### The CRC.16 format

Established from a real-world sample: a `CRC.16` file is **exactly 4 ASCII
characters of the lowercase hex CRC — no line ending, no file name**.

Example: for `DLSCRIPT.TXT` with CRC `82d7`, the CRC.16 content is the bytes
`38 32 64 37` (ASCII `"82d7"`).

Consequence of the format: the manifest is bound to a file by **location, not
by name** — one folder = one CRC.16 for one adjacent file. When processing
multiple files from the same directory, the utility warns that the manifest
will end up holding only the last file's checksum.

### Verification (rns510crc.py)

| File | Whole-file CRC | Cross-check |
|---|---|---|
| GATEWAY.FLI | `04d0` | ✔ matches the original exe run |
| DLSCRIPT.TXT | `82d7` | ✔ confirmed by the user |

`--verify` was tested live: before corruption — OK; after flipping one byte —
`MISMATCH: CRC.16 = 82d7, actual = 92f6`.

---

## 4. How the two utilities differ

| | flicrc.py | rns510crc.py |
|---|---|---|
| Purpose | CRC field in the FLI header (versions 0x02/0x10/0x11) | CRC.16 manifests for RNS 510 discs (scripts, FLI) |
| CRC data range | payload: `0x20 … 0x20 + payload_len` | whole file: `0 … len` |
| Result stored in | u32 BE at `0x10` (2 meaningful bytes at `0x12`) | separate file `CRC.16`, 4 ASCII bytes |

## 5. Recommended workflow when modifying files

1. Modify the payload of an FLI file.
2. `python flicrc.py FILE --fix` — refresh the header CRC.
3. `python rns510crc.py FILE` — refresh the CRC.16 next to the file.

After this the file is valid for both consumers (the unit firmware checker
and the RNS 510 update engine).

## 6. Notes / open items

- The header field at `0x18` is still undecoded; observations for version
  0x02 files: `44 2A 0A 00 00 00 20 20` / `A5 2A 04 00 00 00 20 20`,
  for 0x10: `44 34 00 01 00 07 01 00`, for 0x11: `44 55 00 09 00 01 80 20`.
- The `#CRC16:xxxx` lines found at the end of some files (e.g. `VERSION.TXT`
  ending with `#CRC16:103e`) are a second checksum storage location; an
  `--embed` mode can be added once more samples are confirmed.
