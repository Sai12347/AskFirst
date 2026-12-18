from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

from app.schemas import DataProfile, DataReadiness, PIIDetection

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

MISSING_SENTINELS = {"", "na", "n/a", "null", "none", "nan", "-", "--", "unknown"}

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
AADHAAR_RE = re.compile(r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{9}(?!\d)|(?<!\d)\+?\d{1,3}[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"
)


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    s = str(val).strip().lower()
    return s in MISSING_SENTINELS


def _scan_pii(texts: list[str]) -> PIIDetection:
    email_hits = 0
    phone_hits = 0
    aadhaar_hits = 0
    categories: list[str] = []

    for text in texts:
        if not text:
            continue
        emails = EMAIL_RE.findall(text)
        email_hits += len(emails)

        # Match Aadhaar first, then mask it before checking phones so 12-digit IDs don't double-count as phones
        aadhaars = AADHAAR_RE.findall(text)
        aadhaar_hits += len(aadhaars)
        masked_for_phone = AADHAAR_RE.sub(" ", text)

        phones = PHONE_RE.findall(masked_for_phone)
        phone_hits += len(phones)

    if email_hits:
        categories.append(f"Email addresses ({email_hits} detected, redacted)")
    if phone_hits:
        categories.append(f"Phone numbers ({phone_hits} detected, redacted)")
    if aadhaar_hits:
        categories.append(f"Aadhaar-like 12-digit IDs ({aadhaar_hits} detected, redacted)")

    return PIIDetection(
        emails=email_hits,
        phones=phone_hits,
        aadhaar_like=aadhaar_hits,
        samples_redacted=categories,
    )


def _build_readiness(
    *,
    file_type: str,
    row_count: int,
    missing_rate: float,
    duplicate_rate: float,
    pii: PIIDetection,
) -> DataReadiness:
    score = 10
    issues: list[str] = []
    fixes: list[str] = []

    if row_count == 0:
        score -= 5
        issues.append("Uploaded sample contains 0 extractable rows/records.")
        fixes.append("Provide a non-empty export (or OCR scanned PDFs first) with at least 50 representative rows.")
    elif row_count < 20:
        score -= 2
        issues.append(f"Small sample size ({row_count} rows)—too small for reliable evaluation.")
        fixes.append("Export at least 50–200 historical rows covering common and edge cases.")

    if missing_rate >= 0.25:
        score -= 3
        issues.append(f"High missing-value rate ({missing_rate * 100:.1f}% of cells are blank/null).")
        fixes.append("Enforce required fields at intake and backfill/drop incomplete columns before modeling.")
    elif missing_rate >= 0.10:
        score -= 1
        issues.append(f"Moderate missing-value rate ({missing_rate * 100:.1f}% of cells are blank/null).")
        fixes.append("Audit nullable columns and define explicit fallback/imputation rules.")

    if duplicate_rate >= 0.15:
        score -= 2
        issues.append(f"High duplicate row rate ({duplicate_rate * 100:.1f}% exact duplicates).")
        fixes.append("Deduplicate records by primary key or content hash before indexing or training.")
    elif duplicate_rate >= 0.05:
        score -= 1
        issues.append(f"Duplicate rows detected ({duplicate_rate * 100:.1f}% exact duplicates).")
        fixes.append("Add a deduplication step in the ingestion pipeline.")

    if pii.aadhaar_like > 0:
        score -= 3
        issues.append(f"Detected {pii.aadhaar_like} Aadhaar-like 12-digit personal IDs in sample.")
        fixes.append("Strip or tokenize government IDs before any external LLM API call (DPDP compliance).")

    if pii.emails > 0 or pii.phones > 0:
        score -= 1
        issues.append(
            f"Personal contact data found ({pii.emails} emails, {pii.phones} phone numbers)."
        )
        fixes.append("Add automated PII redaction (email/phone masking) prior to prompt assembly and logging.")

    if file_type == "pdf":
        score -= 1
        issues.append("Unstructured PDF input requires text/table parsing and may lose layout fidelity.")
        fixes.append("Prefer structured CSV/DB exports where available, or add a dedicated PDF/OCR parser with validation.")

    if not issues:
        issues.append("No major structural or PII blockers detected in this sample.")
        fixes.append("Freeze a 50-row golden slice from this dataset to use in the offline eval suite.")

    return DataReadiness(
        score=max(1, min(10, score)),
        issues=issues,
        fixes=fixes,
    )


def _profile_tabular(
    *, filename: str, file_type: str, headers: list[str], rows: list[list[Any]]
) -> DataProfile:
    row_count = len(rows)
    col_count = max(len(headers), max((len(r) for r in rows), default=0))
    total_cells = row_count * col_count if row_count and col_count else 0

    missing_cells = 0
    seen_rows: set[tuple[str, ...]] = set()
    duplicate_rows = 0
    all_texts: list[str] = []

    for r in rows:
        padded = list(r) + [None] * max(0, col_count - len(r))
        norm_row: list[str] = []
        for cell in padded[:col_count]:
            if _is_missing(cell):
                missing_cells += 1
                norm_row.append("")
            else:
                text = str(cell).strip()
                norm_row.append(text)
                all_texts.append(text)
        key = tuple(norm_row)
        if key in seen_rows:
            duplicate_rows += 1
        else:
            seen_rows.add(key)

    missing_rate = round(missing_cells / total_cells, 4) if total_cells else 0.0
    duplicate_rate = round(duplicate_rows / row_count, 4) if row_count else 0.0
    pii = _scan_pii(all_texts)
    readiness = _build_readiness(
        file_type=file_type,
        row_count=row_count,
        missing_rate=missing_rate,
        duplicate_rate=duplicate_rate,
        pii=pii,
    )

    return DataProfile(
        filename=filename,
        file_type=file_type,
        row_count=row_count,
        column_count=col_count,
        columns=[str(h).strip() for h in headers if str(h).strip()][:25],
        missing_value_rate=missing_rate,
        duplicate_rate=duplicate_rate,
        pii_detected=pii,
        readiness=readiness,
    )


def _profile_csv(filename: str, content: bytes) -> DataProfile:
    decoded = content.decode("utf-8-sig", errors="replace")
    reader = list(csv.reader(io.StringIO(decoded)))
    non_empty = [r for r in reader if any(str(c).strip() for c in r)]
    if not non_empty:
        return _profile_tabular(filename=filename, file_type="csv", headers=[], rows=[])
    headers = non_empty[0]
    rows = non_empty[1:]
    return _profile_tabular(filename=filename, file_type="csv", headers=headers, rows=rows)


def _profile_xlsx(filename: str, content: bytes) -> DataProfile:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    raw_rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    non_empty = [r for r in raw_rows if any(c is not None and str(c).strip() for c in r)]
    if not non_empty:
        return _profile_tabular(filename=filename, file_type="xlsx", headers=[], rows=[])
    headers = [str(c) if c is not None else "" for c in non_empty[0]]
    rows = non_empty[1:]
    return _profile_tabular(filename=filename, file_type="xlsx", headers=headers, rows=rows)


def _profile_pdf(filename: str, content: bytes) -> DataProfile:
    reader = PdfReader(io.BytesIO(content))
    pages_text: list[str] = []
    empty_pages = 0
    lines: list[str] = []

    for page in reader.pages:
        txt = (page.extract_text() or "").strip()
        if not txt:
            empty_pages += 1
        else:
            pages_text.append(txt)
            lines.extend([ln.strip() for ln in txt.splitlines() if ln.strip()])

    row_count = len(lines)
    total_pages = len(reader.pages)
    missing_rate = round(empty_pages / total_pages, 4) if total_pages else 1.0

    seen: set[str] = set()
    dup_count = 0
    for ln in lines:
        if ln in seen:
            dup_count += 1
        else:
            seen.add(ln)
    duplicate_rate = round(dup_count / row_count, 4) if row_count else 0.0

    pii = _scan_pii(pages_text)
    readiness = _build_readiness(
        file_type="pdf",
        row_count=row_count,
        missing_rate=missing_rate,
        duplicate_rate=duplicate_rate,
        pii=pii,
    )

    return DataProfile(
        filename=filename,
        file_type="pdf",
        row_count=row_count,
        column_count=total_pages,
        columns=[f"PDF pages: {total_pages}"],
        missing_value_rate=missing_rate,
        duplicate_rate=duplicate_rate,
        pii_detected=pii,
        readiness=readiness,
    )


def profile_uploaded_file(filename: str, content: bytes) -> DataProfile:
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds 10 MB sample limit.")

    ext = Path(filename or "").suffix.lower()
    if ext == ".csv":
        return _profile_csv(filename, content)
    if ext == ".xlsx":
        return _profile_xlsx(filename, content)
    if ext == ".pdf":
        return _profile_pdf(filename, content)
    raise ValueError("Unsupported file type. Please upload a .csv, .xlsx, or .pdf sample.")
