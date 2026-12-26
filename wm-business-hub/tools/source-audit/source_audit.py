#!/usr/bin/env python3
"""Owner-operated, read-only discovery/backup for the four approved WM Sheets.

No network calls on import; no production database or write API. Credentials
are obtained explicitly by the operator and never returned or written.
"""
from __future__ import annotations
import argparse
import dataclasses
import datetime as dt
import decimal
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote
from collections import Counter

SCHEMA_VERSION = 1
SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
SHEET_BASE = "https://sheets.googleapis.com/v4/spreadsheets/"
MAX_CELLS = 250_000
MAX_SOURCE_CELLS = 2_000_000
_UNSET = object()
MAX_RESPONSE = 20 * 1024 * 1024


@dataclasses.dataclass(frozen=True)
class Source:
    key: str
    label: str
    kind: str
    spreadsheet_id: str | None = None
    approved_gid: int | None = None


# Exactly the eight data sources approved in chat on 14 December.
# The four non-Sheets sources are inventory-only, not fetched by this CLI.
SOURCES = {
    "jobs": Source("jobs", "รายการงานและกำไร ปี 2569", "sheet", "1Dl3Sa2AnQtreBTSE3lRg7l24IYGm9x319gC2noSAaz8", 374013190),
    "customers": Source("customers", "ฐานข้อมูลและประวัติลูกค้า", "sheet", "1vCzOike8NEq7ZQtlE8XSLA9Q7_9-pNe48Emb0bud-Mk", 74508601),
    "ledger": Source("ledger", "บันทึกรายรับ–รายจ่าย", "sheet", "165IEyKa_GLV914KWqrycTr17H7ybFBHdbBMnv__XRT8", 0),
    "documents": Source("documents", "ตั้งค่าเอกสารขายและใบเสร็จ", "sheet", "1nWYLTLKxXcWO4XOp9ZIJVxu9P5hu0-pwor_iLDhfab0", 0),
    "line": Source("line", "LINE Official Account", "inventory-only"),
    "billing": Source("billing", "Work Design Billing System", "inventory-only"),
    "command_center": Source("command_center", "WM AI / EMY Command Center", "inventory-only"),
    "website": Source("website", "WM Design Website", "inventory-only"),
}

# These exclusions are permanent for WM Design; no alternate ID or arbitrary
# endpoint is accepted by the tool.
EXCLUDED = ("ค้นหารหัสงานผลิต MEMOIR", "รายการงานทดลอง")
EXCLUSION_RE = re.compile(r"memoir|เมมวาร์|เมมวา|รายการงานทดลอง", re.I)
SENSITIVE_TAB_RE = re.compile(r"line\s*config|config|settings?|token|secret|password|credential|รหัสผ่าน|ตั้งค่า|กุญแจ", re.I)


class AuditError(Exception):
    """Human-safe error. Never include live response bodies or credentials."""


@dataclasses.dataclass(frozen=True)
class Actor:
    """For a future authenticated adapter; caller must obtain this from verified
    membership, not from a request body, URL or client-supplied role."""
    user_id: str
    business_code: str
    role: str


_RAW_ROLES = {
    "jobs": {"owner", "admin", "accounting"},
    "customers": {"owner", "admin"},
    "ledger": {"owner", "admin", "accounting"},
    "documents": {"owner", "admin", "accounting"},
}
_SUMMARY_ROLES = {"owner", "admin", "manager", "accounting"}


def allowed(actor: Actor, key: str, purpose: str) -> bool:
    """Default deny. Metadata, summaries, raw rows and snapshots are distinct."""
    if not actor.user_id or actor.business_code != "WM" or key not in SOURCES:
        return False
    if purpose == "inventory":
        return actor.role in _SUMMARY_ROLES
    if purpose == "read_summary":
        return actor.role in _SUMMARY_ROLES and SOURCES[key].kind == "sheet"
    if purpose == "read_raw":
        return actor.role in _RAW_ROLES.get(key, set())
    if purpose == "backup":
        return actor.role in {"owner", "admin"} and SOURCES[key].kind == "sheet"
    return False  # No import/mutation permission in this phase.


def require_sheet(key: str, asserted_id=_UNSET) -> Source:
    source = SOURCES.get(key)
    if not source or source.kind != "sheet":
        raise AuditError("Only the four approved WM spreadsheet keys can be read")
    if asserted_id is not _UNSET and asserted_id != source.spreadsheet_id:
        raise AuditError("Source identifier does not match the approved WM registry")
    return source


def tab_skip(title: str, hidden: bool = False) -> str | None:
    if EXCLUSION_RE.search(title):
        return "excluded_memoir"
    if SENSITIVE_TAB_RE.search(title):
        return "sensitive_config_metadata_only"
    if hidden:
        return "hidden_metadata_only"
    return None


def _date_json(v):
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return str(v)
    raise TypeError(type(v).__name__)


def _json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, default=_date_json, allow_nan=False) + "\n").encode()


def private_dir(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=False, exist_ok=False)
    if path.is_symlink():
        raise AuditError("Output must not be a symlink")
    os.chmod(path, 0o700)
    return path


def write_private(path: Path, value) -> str:
    data = _json_bytes(value)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return hashlib.sha256(data).hexdigest()


def _json_response(response):
    if response.status_code != 200:
        raise AuditError(f"Read-only Google Sheets request failed (HTTP {response.status_code})")
    if len(response.content) > MAX_RESPONSE:
        raise AuditError("Response exceeds safe local backup size; export the workbook instead")
    try:
        return response.json()
    except ValueError:
        raise AuditError("Invalid Google Sheets response") from None


class GoogleReadonly:
    """Fixed host, GET only, exact source IDs, no arbitrary URLs or write calls."""
    def __init__(self, transport):
        self.transport = transport

    def get(self, source: Source, suffix="", params=None):
        require_sheet(source.key, source.spreadsheet_id)
        if suffix and (not suffix.startswith("/values/") or "/" in suffix[len("/values/"):]):
            raise AuditError("Unsupported read-only Sheets endpoint")
        url = SHEET_BASE + source.spreadsheet_id + suffix
        for attempt in range(3):
            try:
                response = self.transport.get(url, params=params or {}, timeout=40, allow_redirects=False)
            except Exception:
                raise AuditError("Could not access Google Sheets; verify authorized credentials and network") from None
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                return _json_response(response)
            time.sleep(2 ** attempt)

    def metadata(self, source):
        result = self.get(source, params={"fields":"spreadsheetId,properties(title),sheets(properties(sheetId,title,hidden,gridProperties(rowCount,columnCount)))"})
        if result.get("spreadsheetId") != source.spreadsheet_id or EXCLUSION_RE.search(result.get("properties", {}).get("title", "")):
            raise AuditError("Returned workbook identity is not consistent with approved WM source")
        return result

    def values(self, source, title, render):
        raise AuditError("Full worksheet value reads are disabled in the readiness phase")


def readonly_session():
    """Explicit service-account credentials only; no ADC ambient sign-in."""
    filename = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not filename:
        raise AuditError("Set GOOGLE_APPLICATION_CREDENTIALS to an authorized service account file outside the repository")
    try:
        from google.oauth2.service_account import Credentials
        from google.auth.transport.requests import AuthorizedSession
        credential = Credentials.from_service_account_file(filename, scopes=[SCOPE])
        return AuthorizedSession(credential)
    except Exception:
        raise AuditError("Could not initialize read-only Sheets credentials; install google-auth[requests] and verify the file") from None


def google_snapshot(api: GoogleReadonly, source: Source) -> dict:
    """Former full-workbook reader is intentionally disabled.

    The exact workbook ID does not attest the business ownership of every tab
    or individual row. Keep this callable as a fail-closed compatibility shim.
    """
    require_sheet(source.key, source.spreadsheet_id)
    raise AuditError("Raw live snapshots are disabled; run the metadata preflight instead")


def google_preflight(api: GoogleReadonly, source: Source) -> dict:
    """Verify the registered worksheet identity and a bounded header only.

    Return status/counts, never spreadsheet IDs, tab titles, cell values,
    formulas, customer identities, monetary values or raw response bodies.
    """
    require_sheet(source.key, source.spreadsheet_id)
    data = api.metadata(source)
    props = [item.get("properties", {}) for item in data.get("sheets", [])]
    candidates = [p for p in props if p.get("sheetId") == source.approved_gid]
    if len(candidates) != 1:
        raise AuditError("Expected unique worksheet ID missing; no cells read")
    p = candidates[0]
    title = p.get("title", "")
    if not title or tab_skip(title, p.get("hidden", False)):
        raise AuditError("Expected worksheet is hidden or denied; no cells read")
    result = {"key": source.key, "identity_verified": True,
              "visible_registered_sheet": True, "workbook_tab_count": len(props),
              "scope": "metadata_and_header_only", "raw_collection_enabled": False,
              "production_enabled": False}
    # The registered jobs workbook and customer lookup may include records
    # originating in other businesses. Their row-level ownership cannot be
    # proved by titles or header matches. Do not even query their cells here.
    if source.key in {"jobs", "customers"}:
        result["status"] = "requires_separate_wm_only_source"
        return result
    # Only the registered ledger/document header tab may receive this bounded,
    # header-only read. Do not follow other tabs or formula references.
    ranges = {"ledger": ("A1:H1", 8, "ledger"),
              "documents": ("A1:I1", 9, "doc_header")}
    window, width, rule_key = ranges[source.key]
    grid = p.get("gridProperties", {})
    if grid.get("rowCount", 0) < 1 or grid.get("columnCount", 0) < width:
        raise AuditError("Expected header range is outside the registered worksheet")
    if source.key == "ledger" and title not in {"ชีต1", "Sheet1"}:
        raise AuditError("Registered ledger worksheet title changed; review before reading")
    if source.key == "documents" and title != "DocHeader":
        raise AuditError("Registered document worksheet title changed; review before reading")
    a1 = "'" + title.replace("'", "''") + "'!" + window
    payload = api.get(source, suffix="/values/" + quote(a1, safe=""), params={
        "majorDimension": "ROWS", "valueRenderOption": "FORMATTED_VALUE"
    })
    normalized_range = payload.get("range", "")
    if normalized_range not in {a1, title + "!" + window}:
        raise AuditError("Returned header range did not match the requested worksheet")
    rows = payload.get("values", [])
    if not isinstance(rows, list) or len(rows) > 1 or any(
            not isinstance(row, list) or len(row) > width for row in rows):
        raise AuditError("Header response is not bounded; no data retained")
    _, fields, required = MAP_RULES[rule_key]
    found = identify_columns(rows, fields, required)
    result["status"] = "header_verified_review_roles" if found else "requires_header_review"
    result["matched_field_count"] = len(found[1]) if found else 0
    return result

def offline_snapshot(source: Source, path: Path, asserted_id: str) -> dict:
    require_sheet(source.key, asserted_id)
    if source.key in {"jobs", "customers"}:
        raise AuditError("Mixed jobs/customer sources require a separate attested WM-only source")
    if path.suffix.lower() != ".xlsx" or EXCLUSION_RE.search(path.name):
        raise AuditError("Only attested WM .xlsx exports are accepted; MEMOIR files are excluded")
    try:
        import openpyxl
        # Read-only mode avoids executing formulas, scripts, macros or external links.
        formulas_book = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
        values_book = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception:
        raise AuditError("Could not read the supplied .xlsx export") from None
    tabs, skipped = [], []
    cell_count=0
    try:
        for ws in formulas_book.worksheets:
            reason = tab_skip(ws.title, ws.sheet_state != "visible")
            allowed_titles = {"ledger": {"ชีต1", "Sheet1"}, "documents": {"DocHeader", "DocItems"}}
            if not reason and ws.title not in allowed_titles.get(source.key, set()):
                reason = "outside_explicit_offline_sheet_scope"
            if reason:
                skipped.append({"title":ws.title,"gid":None,"reason":reason})
                continue
            if ws.max_row and ws.max_column and ws.max_row * ws.max_column > MAX_CELLS:
                raise AuditError("Export tab exceeds safe snapshot size")
            formulas = [list(row) for row in ws.iter_rows(values_only=True)]
            values = [list(row) for row in values_book[ws.title].iter_rows(values_only=True)]
            if sum(map(len, formulas)) > MAX_CELLS or sum(map(len, values)) > MAX_CELLS:
                raise AuditError("Export tab exceeds safe snapshot size")
            cell_count += sum(map(len,values))+sum(map(len,formulas))
            if cell_count > MAX_SOURCE_CELLS:
                raise AuditError("Approved export exceeds per-workbook safe local backup limit")
            tabs.append({"title":ws.title,"gid":None,"values":values,"formulas":formulas,"first_row":1})
    finally:
        formulas_book.close()
        values_book.close()
    return {"version":SCHEMA_VERSION,"key":source.key,"spreadsheet_id":source.spreadsheet_id,
            "identity":"operator_attested_export_not_verified_google_id",
            "captured_at":dt.datetime.now(dt.timezone.utc).isoformat(),"title":source.label,
            "tabs":tabs,"skipped":skipped,
            "limitations":["spreadsheet ID cannot be independently verified from an XLSX export; operator attests source",
                           "calculated formula values may be absent or stale in XLSX cache",
                           "values and formulas only; not full formatting, revision history, Apps Script or hidden/config tabs"]}


def _norm(value) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", str(value or "")).lower() if c.isalnum() or unicodedata.category(c).startswith("M") or c == "%")


ALIASES = {
    "status": ("สถานะ", "status"),
    "date": ("วันที่", "วันรับงาน", "วันที่รับงาน", "วันที่บันทึก", "date", "timestamp"),
    "customer": ("ลูกค้า", "ชื่อลูกค้า", "ชื่อผู้ซื้อ", "customer", "customer name"),
    "description": ("รายละเอียดงาน", "ประเภทงาน", "ชื่องาน", "รายละเอียด", "รายการงาน", "รายการ", "description", "job", "service"),
    "total": ("ยอดรวม", "ราคารวม", "รวม", "ยอดรวมทั้งสิ้น", "total", "subtotal"),
    "paid": ("ชำระแล้ว", "ยอดชำระ", "ยอดรับชำระ", "paid"),
    "withhold": ("หัก 3%", "หัก ณ ที่จ่าย 3%", "หัก ณ ที่จ่าย", "withholding", "wht"),
    "outstanding": ("ยอดค้าง", "คงเหลือ", "ยอดคงเหลือ", "outstanding", "balance"),
    "cost": ("ต้นทุนรวม", "ต้นทุน", "ราคาต้นทุน", "cost"),
    "profit": ("กำไรสุทธิ", "กำไร", "profit"),
    "type": ("ประเภท", "ประเภทรายการ", "ประเภทบัญชี", "ประเภทเอกสาร", "ประเภท (รายรับ/รายจ่าย)", "type", "document type"),
    "category": ("หมวดหมู่", "หมวด", "category"),
    "amount": ("ยอดเงิน", "จำนวนเงิน", "จำนวนเงิน (บาท)", "ราคา", "amount"),
    "ref": ("ref", "เลขอ้างอิง", "reference", "เลขที่อ้างอิง", "เลขอ้างอิงรายการ", "เลขที่รายการ"),
    "slip_url": ("ลิงก์สลิป", "ลิงก์สลิป (ถ้ามี)", "รูปสลิป", "slip url", "slip link", "url"),
    "detail": ("รายละเอียดเพิ่มเติม", "หมายเหตุ", "รายละเอียด", "detail", "note", "notes"),
    "document_no": ("เลขที่เอกสาร", "doc no", "document no", "เลขที่บิล"),
    "discount": ("ส่วนลด", "discount"),
    "net_total": ("ยอดสุทธิ", "ยอดชำระสุทธิ", "รวมสุทธิ", "net total", "grand total"),
    "pdf_url": ("ลิงก์ pdf", "pdf", "pdf url", "ไฟล์ pdf"),
    "qty": ("จำนวน", "qty", "quantity"),
    "unit_price": ("ราคาต่อหน่วย", "ราคาต่อชิ้น", "ราคาต่อหน่วยบาท", "unit price", "price"),
    "line_total": ("ยอดรวม", "รวม", "total", "line total"),
    "rate": ("เรต", "เรตราคา", "ราคาต่อตารางเมตร", "rate"),
}
ALIASES = {k: {_norm(v) for v in values} for k, values in ALIASES.items()}

MAP_RULES = {
    "jobs": ("jobs", ("status", "date", "customer", "description", "total", "paid", "withhold", "outstanding", "cost", "profit"), ("status", "customer", "total", "paid", "outstanding")),
    "ledger": ("ledger", ("date", "type", "category", "description", "amount", "ref", "slip_url", "detail"), ("date", "type", "amount", "ref")),
    "doc_header": ("doc_header", ("date", "document_no", "type", "customer", "total", "discount", "withhold", "net_total", "pdf_url", "detail"), ("document_no", "customer", "net_total")),
    "doc_items": ("doc_items", ("document_no", "description", "qty", "unit_price", "line_total"), ("document_no", "description", "qty", "line_total")),
    "customers": ("customer_history", ("date", "customer", "description", "total", "amount", "cost", "rate", "detail"), ("customer", "description")),
}
MONETARY = {"total","paid","withhold","outstanding","cost","profit","amount","discount","net_total","unit_price","line_total","rate","qty"}


def choose_rule(source_key, title, gid):
    if source_key == "jobs":
        # Never normalize summaries, lookup pages, or bot intake schemas as production jobs.
        if gid == SOURCES["jobs"].approved_gid or _norm(title) == _norm("📌 รายการงานและกำไร"):
            return MAP_RULES["jobs"]
    if source_key == "ledger" and (gid == SOURCES["ledger"].approved_gid or title in {"ชีต1","Sheet1"}):
        return MAP_RULES["ledger"]
    if source_key == "documents":
        if title == "DocHeader":
            return MAP_RULES["doc_header"]
        if title == "DocItems":
            return MAP_RULES["doc_items"]
    if source_key == "customers" and gid != SOURCES["customers"].approved_gid and not re.search(r"ค้นหา|สอบถาม|dashboard|เรตราคา", title, re.I):
        return MAP_RULES["customers"]
    return None


def identify_columns(rows, fields, required):
    for number, row in enumerate(rows[:8], 1):
        by_field = {field:[i for i, v in enumerate(row) if _norm(v) in ALIASES[field]] for field in fields}
        cols = {field:positions[0] for field, positions in by_field.items() if len(positions)==1}
        if len(set(cols.values())) != len(cols):
            continue  # ambiguous aliases, never assume a positional mapping
        if all(field in cols for field in required):
            return number, cols
    return None


def decimal_string(value):
    if value is None or isinstance(value,bool) or value == "":
        return None
    try:
        text = str(value).replace(",", "").strip()
        if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
            return None
        number = decimal.Decimal(text)
        return format(number, "f") if number.is_finite() else None
    except decimal.InvalidOperation:
        return None


def field_value(row, i):
    return row[i] if i < len(row) else None


def mapping_report(snapshot, include_records=False):
    source = require_sheet(snapshot.get("key"), snapshot.get("spreadsheet_id"))
    if snapshot.get("version") != SCHEMA_VERSION or snapshot.get("identity") not in {"verified_google_id","operator_attested_export_not_verified_google_id"}:
        raise AuditError("Unrecognized snapshot format")
    report, records = [], []
    for tab in snapshot.get("tabs", []):
        title, gid = tab["title"], tab.get("gid")
        if tab_skip(title):
            raise AuditError("Snapshot contains a denied tab; refuse mapping")
        rows = tab["values"]
        rule = choose_rule(source.key,title,gid)
        if not rule:
            report.append({"title":title,"gid":gid,"status":"backup_only_not_mapped","rows":len(rows)})
            continue
        entity, fields, required = rule
        found = identify_columns(rows,fields,required)
        if not found:
            report.append({"title":title,"gid":gid,"status":"needs_header_review","rows":len(rows)})
            continue
        header_row, cols = found
        counts=Counter()
        seen_refs=set()
        for number,row in enumerate(rows[header_row:],header_row+1):
            if not any(v is not None and v != "" for v in row):
                continue
            raw={field:field_value(row,i) for field,i in cols.items()}
            # Summary rows or partial records aren't silently treated as jobs/payments.
            if not all(raw.get(field) is not None and raw.get(field) != "" for field in required):
                counts["needs_required_values"]+=1
                continue
            if entity == "jobs" and not re.search(r"CLOSED|WAITING50%|WAITING|IN PROGRESS",str(raw["status"]),re.I):
                counts["status_needs_review"]+=1
                continue
            warnings=[]
            numeric={}
            for field,value in raw.items():
                if field in MONETARY and value is not None and value != "":
                    parsed=decimal_string(value)
                    if parsed is None:
                        warnings.append(f"invalid_{field}")
                    else:
                        numeric[field]=parsed
            if entity=="jobs" and "withhold" in cols and all(x in numeric for x in ("total","paid","outstanding")) and (raw.get("withhold") in (None,"") or "withhold" in numeric):
                expected=decimal.Decimal(numeric["total"])-decimal.Decimal(numeric["paid"])-decimal.Decimal(numeric.get("withhold","0"))
                if expected!=decimal.Decimal(numeric["outstanding"]):
                    warnings.append("balance_mismatch")
            if entity=="ledger":
                ref=str(raw.get("ref") or "").strip()
                if not ref or ref=="-":
                    warnings.append("ref_needs_review")
                elif ref in seen_refs:
                    warnings.append("duplicate_ref_in_snapshot")
                else:
                    seen_refs.add(ref)
            for warning in warnings:
                counts[warning]+=1
            counts["preview_records"]+=1
            if include_records:
                # Locator is provisional, never an immutable business ID; row sorting can change it.
                records.append({"source":source.key,"spreadsheet_id":source.spreadsheet_id,"tab":title,"gid":gid,"row":number,
                                "entity":entity,"raw":raw,"numeric":numeric,"warnings":warnings})
        report.append({"title":title,"gid":gid,"status":"preview_only","header_row":header_row,
                       "mapping":{field:i+1 for field,i in cols.items()},"counts":dict(counts)})
    return {"key":source.key,"identity":snapshot["identity"],"tabs":report,
            "skipped":snapshot.get("skipped",[]),"preview_records":records if include_records else None}


def save_snapshots(out: Path, snapshots: list[dict], include_records=False):
    keys=[snapshot.get("key") for snapshot in snapshots]
    if not keys or len(set(keys))!=len(keys):
        raise AuditError("Snapshots must contain distinct approved source keys")
    # Validate every source and tab before persisting any raw data.
    mappings=[mapping_report(snapshot,include_records) for snapshot in snapshots]
    out=private_dir(out)
    manifest={"version":SCHEMA_VERSION,"scope":"WM only","contains_raw_customer_data":True,
              "excluded_sources":list(EXCLUDED),"files":[]}
    for snapshot,mapping in zip(snapshots,mappings):
        key=snapshot["key"]
        digest=write_private(out/f"{key}.snapshot.json",snapshot)
        mhash=write_private(out/f"{key}.mapping.json",mapping)
        manifest["files"].append({"key":key,"identity":snapshot["identity"],"snapshot_sha256":digest,"mapping_sha256":mhash,
                                  "tab_count":len(snapshot["tabs"]),"skipped_tab_count":len(snapshot["skipped"])})
    write_private(out/"manifest.json",manifest)
    return manifest


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("inventory",help="print the eight approved source labels only")
    live=sub.add_parser("google",help="metadata and bounded header preflight only; no snapshots or mutations")
    live.add_argument("--source",action="append",required=True,choices=[k for k,v in SOURCES.items() if v.kind=="sheet"])
    offline=sub.add_parser("offline",help="use explicitly attested local XLSX exports without network access")
    offline.add_argument("--manifest",type=Path,required=True,help='JSON array of {"key","spreadsheet_id","path"}')
    live.add_argument("--confirm-wm-only",action="store_true",required=True)
    for command in (offline,):
        command.add_argument("--out",type=Path,required=True,help="new private output directory (not a Git repository)")
        command.add_argument("--confirm-wm-only",action="store_true",required=True)
        command.add_argument("--include-records",action="store_true",help="include private row previews in addition to mapping statistics")
    args=parser.parse_args(argv)
    try:
        if args.command=="inventory":
            print(json.dumps([{"key":k,"label":v.label,"kind":v.kind} for k,v in SOURCES.items()],ensure_ascii=False,indent=2))
            return 0
        if args.command == "google":
            if len(set(args.source)) != len(args.source):
                raise AuditError("Duplicate source selected")
            api = GoogleReadonly(readonly_session())
            results = [google_preflight(api, require_sheet(key)) for key in args.source]
            print(json.dumps({"status": "readiness_preflight_only", "sources": results}, ensure_ascii=False))
            return 0
        # Refuse output below a git checkout: this tool handles confidential business data.
        out=args.out.resolve()
        if any((p/".git").is_file() or (p/".git"/"HEAD").is_file() for p in [out,*out.parents]):
            raise AuditError("Raw snapshots must be outside Git working trees")
        if out.exists() or args.out.is_symlink():
            raise AuditError("Choose a new output directory; existing snapshots are never overwritten")
        snapshots=[]
        if args.command == "offline":
            with args.manifest.open(encoding="utf-8") as handle:
                entries=json.load(handle)
            if not isinstance(entries,list) or not entries:
                raise AuditError("Invalid offline manifest")
            keys=[]
            for item in entries:
                if not isinstance(item,dict) or set(item)!={"key","spreadsheet_id","path"}:
                    raise AuditError("Offline manifest must explicitly identify each approved export")
                source=require_sheet(item["key"],item["spreadsheet_id"])
                if source.key in keys:
                    raise AuditError("Duplicate source selected")
                keys.append(source.key)
                snapshots.append(offline_snapshot(source,Path(item["path"]),item["spreadsheet_id"]))
        manifest=save_snapshots(out,snapshots,args.include_records)
        print(json.dumps({"status":"private_snapshot_created","sources":[v["key"] for v in manifest["files"]],
                          "tab_counts":{v["key"]:v["tab_count"] for v in manifest["files"]}},ensure_ascii=False))
        return 0
    except (AuditError, OSError, ValueError, TypeError):
        # Only explicit AuditError messages contain reviewed, non-secret text.
        exc=sys.exc_info()[1]
        print("ERROR: "+(str(exc) if isinstance(exc,AuditError) else "Could not complete safely; check manifest, output path and local permissions"),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
