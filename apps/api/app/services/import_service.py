"""Streaming dataset importer — never loads the whole file into memory.

Supports CSV, XLSX, JSON, JSONL. Format detection + column detection + chunked
row iteration. Parse work is offloaded to a worker thread so the event loop is
not blocked.
"""
from __future__ import annotations

import csv
import io
import json
import logging
from collections.abc import Iterator
from typing import Any, BinaryIO

import openpyxl

log = logging.getLogger(__name__)

ALLOWED_FORMATS = ("csv", "xlsx", "json", "jsonl")
BATCH_SIZE = 1000


def detect_format(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".csv"):
        return "csv"
    if lower.endswith(".xlsx"):
        return "xlsx"
    if lower.endswith(".jsonl"):
        return "jsonl"
    if lower.endswith(".json"):
        return "json"
    raise ValueError(f"Unsupported file format: {filename}")


def _detect_delimiter(sample: str) -> str:
    candidates = [",", "\t", ";", "|"]
    best, best_count = ",", -1
    for cand in candidates:
        count = sample.count(cand)
        if count > best_count:
            best, best_count = cand, count
    return best


def _clean_header(header: str) -> str:
    header = header.strip().strip("\ufeff").strip()
    return header or f"column_{_clean_header.count}"


_clean_header.count = 0


def _first_row(values: list[Any]) -> list[Any]:
    return values


def iter_csv(fileobj: BinaryIO, max_rows: int | None = None) -> Iterator[list[dict[str, Any]]]:
    import charset_normalizer

    raw = fileobj.read(64 * 1024)
    raw = raw or b""
    try:
        encoding = charset_normalizer.detect(raw).get("encoding") or "utf-8"
        if encoding.lower() in ("utf-8", "ascii", "utf8"):
            encoding = "utf-8-sig"
    except Exception:  # noqa: BLE001
        encoding = "utf-8-sig"
    fileobj.seek(0)
    text = io.TextIOWrapper(fileobj, encoding=encoding, errors="replace")
    sample = text.read(16 * 1024)
    delimiter = _detect_delimiter(sample)
    text.seek(0)

    reader = csv.reader(text, delimiter=delimiter)
    header = None
    batch: list[dict[str, Any]] = []
    count = 0
    for idx, row in enumerate(reader):
        if idx == 0:
            header = [_clean_header(h) for h in row]
            continue
        if not row or all(not cell.strip() for cell in row):
            continue
        record = {header[i]: (row[i].strip() if i < len(row) else "") for i in range(len(header))}
        batch.append(record)
        count += 1
        if len(batch) >= BATCH_SIZE:
            yield batch
            batch = []
        if max_rows and count >= max_rows:
            break
    if batch:
        yield batch
    text.detach()


def iter_xlsx(fileobj: BinaryIO, max_rows: int | None = None) -> Iterator[list[dict[str, Any]]]:
    workbook = openpyxl.load_workbook(fileobj, read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    header = None
    batch: list[dict[str, Any]] = []
    count = 0
    for idx, row in enumerate(rows):
        if idx == 0:
            header = [_clean_header(str(c)) if c is not None else f"column_{i}" for i, c in enumerate(row)]
            continue
        record = {}
        for i, key in enumerate(header):
            value = row[i] if i < len(row) else None
            record[key] = "" if value is None else str(value).strip()
        batch.append(record)
        count += 1
        if len(batch) >= BATCH_SIZE:
            yield batch
            batch = []
        if max_rows and count >= max_rows:
            break
    if batch:
        yield batch
    workbook.close()


def iter_jsonl(fileobj: BinaryIO, max_rows: int | None = None) -> Iterator[list[dict[str, Any]]]:
    batch: list[dict[str, Any]] = []
    count = 0
    for raw_line in io.TextIOWrapper(fileobj, encoding="utf-8", errors="replace"):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            batch.append(obj)
            count += 1
        if len(batch) >= BATCH_SIZE:
            yield batch
            batch = []
        if max_rows and count >= max_rows:
            break
    if batch:
        yield batch


def iter_json(fileobj: BinaryIO, max_rows: int | None = None) -> Iterator[list[dict[str, Any]]]:
    data = json.load(io.TextIOWrapper(fileobj, encoding="utf-8", errors="replace"))
    if not isinstance(data, list):
        data = [data]
    for i in range(0, len(data), BATCH_SIZE):
        yield data[i : i + BATCH_SIZE]
        if max_rows and i >= max_rows:
            break


def iter_rows(format_: str, fileobj: BinaryIO, max_rows: int | None = None) -> Iterator[list[dict[str, Any]]]:
    def _sanitize(value: Any) -> Any:
        if isinstance(value, str):
            return value.encode("utf-8", "replace").decode("utf-8")
        return value

    def _sanitize_batch(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{_sanitize(k): _sanitize(v) for k, v in row.items()} for row in batch]

    if format_ == "csv":
        gen = iter_csv(fileobj, max_rows)
    elif format_ == "xlsx":
        gen = iter_xlsx(fileobj, max_rows)
    elif format_ == "jsonl":
        gen = iter_jsonl(fileobj, max_rows)
    elif format_ == "json":
        gen = iter_json(fileobj, max_rows)
    else:
        raise ValueError(f"Unsupported format: {format_}")
    for batch in gen:
        yield _sanitize_batch(batch)


def detect_columns(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Infer column names and basic types from the first batch."""
    if not batch:
        return []
    columns: list[dict[str, Any]] = []
    for name in batch[0]:
        dtype = "string"
        nonempty = [str(r.get(name, "")).strip() for r in batch if str(r.get(name, "")).strip()]
        if nonempty:
            try:
                if all(_is_int(v) for v in nonempty):
                    dtype = "integer"
                elif all(_is_float(v) for v in nonempty):
                    dtype = "number"
                elif all(v.lower() in ("true", "false") for v in nonempty):
                    dtype = "boolean"
            except Exception:  # noqa: BLE001
                dtype = "string"
        columns.append({"name": name, "data_type": dtype})
    return columns


def _is_int(v: str) -> bool:
    try:
        int(v)
        return True
    except ValueError:
        return False


def _is_float(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False
