import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

from source_audit import (
    Actor, AuditError, GoogleReadonly, SOURCES, allowed, google_snapshot,
    mapping_report, offline_snapshot, require_sheet, save_snapshots, main,
)


class Response:
    status_code=200
    def __init__(self, data):
        self.data=data
        self.content=json.dumps(data,ensure_ascii=False).encode()
    def json(self):
        return self.data


class FakeSheetsTransport:
    def __init__(self, source, tabs, values):
        self.source=source
        self.tabs=tabs
        self.values=values
        self.calls=[]
    def get(self, url, **kw):
        self.calls.append((unquote(url),kw))
        expected="https://sheets.googleapis.com/v4/spreadsheets/"+self.source.spreadsheet_id
        assert url.startswith(expected)
        assert kw["allow_redirects"] is False
        if url==expected:
            return Response({"spreadsheetId":self.source.spreadsheet_id,"properties":{"title":self.source.label},
                             "sheets":[{"properties":tab} for tab in self.tabs]})
        assert url.startswith(expected+"/values/")
        title=unquote(url[len(expected+"/values/"):])[1:-1].replace("''","'")
        assert kw["params"]["valueRenderOption"] in {"UNFORMATTED_VALUE","FORMULA"}
        return Response({"values":self.values[title]})


class PermissionsTests(unittest.TestCase):
    def test_exact_source_allowlist(self):
        self.assertEqual(len(SOURCES),8)
        self.assertEqual(sum(s.kind=="sheet" for s in SOURCES.values()),4)
        for denied in ("memoir","รายการงานทดลอง","line","billing","command_center","website"):
            with self.assertRaises(AuditError):
                require_sheet(denied)
        with self.assertRaises(AuditError):
            require_sheet("jobs","unapproved_id")
        with self.assertRaises(AuditError):
            require_sheet("jobs",None)

    def test_role_and_tenant_default_deny(self):
        owner=Actor("u1","WM","owner")
        accountant=Actor("u2","WM","accounting")
        self.assertTrue(allowed(owner,"customers","backup"))
        self.assertTrue(allowed(accountant,"ledger","read_raw"))
        self.assertFalse(allowed(accountant,"customers","read_raw"))
        self.assertFalse(allowed(accountant,"ledger","backup"))
        self.assertFalse(allowed(Actor("u3","MEMOIR","owner"),"jobs","backup"))
        self.assertFalse(allowed(Actor("","WM","owner"),"ledger","read_raw"))
        self.assertFalse(allowed(Actor("u4","WM","designer"),"ledger","read_raw"))
        self.assertFalse(allowed(owner,"line","read_raw"))
        self.assertFalse(allowed(owner,"jobs","write"))
        self.assertFalse(allowed(owner,"memoir","inventory"))


class SnapshotTests(unittest.TestCase):
    def test_google_readonly_exact_identity_config_skip_and_job_mapping(self):
        source=SOURCES["jobs"]
        title="📌 รายการงานและกำไร"
        rows=[["📌 สถานะ","📆 วันที่","👤 ลูกค้า","🛠️ รายละเอียดงาน","💰 ยอดรวม","💵 ชำระแล้ว","🧾 หัก 3%","⏳ ยอดค้าง","📦 ต้นทุนรวม","📊 กำไรสุทธิ"],
              ["WAITING50%",46000,"ลูกค้าทดสอบ","ป้าย","1,000","500","30","470",200,800],
              ["CLOSED",46001,"ลูกค้าอื่น","งาน","700","700",0,1,100,600],
              ["SUMMARY",None,None,None,1000,500,0,500]]
        tabs=[{"title":title,"sheetId":source.approved_gid},{"title":"LineConfig","sheetId":77},
              {"title":"รายการงานทดลอง","sheetId":88},{"title":"Hidden sheet","sheetId":99,"hidden":True}]
        transport=FakeSheetsTransport(source,tabs,{title:rows})
        snapshot=google_snapshot(GoogleReadonly(transport),source)
        self.assertEqual(snapshot["identity"],"verified_google_id")
        self.assertEqual(len(transport.calls),3)
        self.assertEqual(len(snapshot["skipped"]),3)
        self.assertNotIn("LineConfig",str([call[0] for call in transport.calls]))
        report=mapping_report(snapshot,True)
        self.assertEqual(report["tabs"][0]["counts"]["preview_records"],2)
        self.assertEqual(report["tabs"][0]["counts"]["balance_mismatch"],1)
        self.assertEqual(report["preview_records"][0]["numeric"]["outstanding"],"470")
        self.assertEqual(report["preview_records"][0]["raw"]["status"],"WAITING50%")
        self.assertEqual(report["preview_records"][0]["row"],2)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"private"
            save_snapshots(out,[snapshot],False)
            import os,stat
            self.assertEqual(stat.S_IMODE(os.stat(out).st_mode),0o700)
            self.assertEqual(stat.S_IMODE(os.stat(out/"jobs.snapshot.json").st_mode),0o600)
            m=json.loads((out/"jobs.mapping.json").read_text())
            self.assertIsNone(m["preview_records"])
            self.assertNotIn("ลูกค้าทดสอบ",(out/"jobs.mapping.json").read_text())
            with self.assertRaises(FileExistsError):
                save_snapshots(out,[snapshot])

    def test_google_mismatching_workbook_refuses_before_row_reads(self):
        source=SOURCES["ledger"]
        fake=FakeSheetsTransport(source,[{"title":"ชีต1","sheetId":source.approved_gid}],{})
        def wrong_metadata(url,**kw):
            return Response({"spreadsheetId":"unapproved","properties":{"title":"MEMOIR"},"sheets":[]})
        fake.get=wrong_metadata
        with self.assertRaises(AuditError):
            google_snapshot(GoogleReadonly(fake),source)

    def test_actual_xlsx_export_offline_formulas_no_network_and_attestation(self):
        import openpyxl
        source=SOURCES["documents"]
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"wm-documents.xlsx"
            book=openpyxl.Workbook()
            h=book.active;h.title="DocHeader";h.append(["วันที่","เลขที่เอกสาร","ประเภทเอกสาร","ชื่อลูกค้า","ยอดสุทธิ"])
            h.append(["2026-12-23","CS2569-TEST","บิลเงินสด","ทดสอบ",150])
            d=book.create_sheet("DocItems");d.append(["เลขที่เอกสาร","รายละเอียด","จำนวน","ราคาต่อหน่วย","ยอดรวม"]);d.append(["CS2569-TEST","ชิ้นงาน",2,75,150]);d["F2"]="=C2*D2"
            book.create_sheet("LineConfig")["A1"]="sensitive-do-not-read"
            book.create_sheet("MEMOIR")["A1"]="separate-business-do-not-read"
            book.save(p)
            snap=offline_snapshot(source,p,source.spreadsheet_id)
            self.assertEqual(snap["identity"],"operator_attested_export_not_verified_google_id")
            self.assertEqual(len(snap["tabs"]),2)
            self.assertNotIn("sensitive-do-not-read",json.dumps(snap,ensure_ascii=False))
            self.assertNotIn("separate-business-do-not-read",json.dumps(snap,ensure_ascii=False))
            self.assertEqual(snap["tabs"][1]["formulas"][1][5],"=C2*D2")
            report=mapping_report(snap,True)
            self.assertEqual([r["entity"] for r in report["preview_records"]],["doc_header","doc_items"])
            self.assertEqual(report["preview_records"][1]["numeric"]["qty"],"2")
            with self.assertRaises(AuditError):
                offline_snapshot(source,p,"wrong_id")
            with self.assertRaises(AuditError):
                offline_snapshot(source,Path(td)/"MEMOIR.xlsx",source.spreadsheet_id)
            manifest=Path(td)/"input.json"
            manifest.write_text(json.dumps([{"key":"documents","spreadsheet_id":source.spreadsheet_id,"path":str(p)}]))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc=main(["offline","--manifest",str(manifest),"--out",str(Path(td)/"out"),"--confirm-wm-only"])
            self.assertEqual(rc,0)
            self.assertIn("private_snapshot_created",out.getvalue())

    def test_unknown_headers_never_guess_and_ledger_duplicates_flagged(self):
        source=SOURCES["ledger"]
        snap={"version":1,"key":"ledger","spreadsheet_id":source.spreadsheet_id,"identity":"verified_google_id",
              "tabs":[{"title":"ชีต1","gid":0,"values":[["unexpected", "header"], [1,2]]}]}
        self.assertEqual(mapping_report(snap)["tabs"][0]["status"],"needs_header_review")
        snap["tabs"][0]["values"]=[["วันที่","ประเภท","หมวดหมู่","รายการ","จำนวนเงิน","REF","ลิงก์สลิป","หมายเหตุ"],
                                     [46000,"รายรับ","งาน","ป้าย","500","r1","url",""],[46001,"รายรับ","งาน","ป้าย","500","r1","url",""]]
        counts=mapping_report(snap,True)["tabs"][0]["counts"]
        self.assertEqual(counts["duplicate_ref_in_snapshot"],1)


if __name__=="__main__":
    unittest.main()
