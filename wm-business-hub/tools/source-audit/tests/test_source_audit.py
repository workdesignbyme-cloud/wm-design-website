import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

from source_audit import (
    Actor, AuditError, GoogleReadonly, SOURCES, allowed, google_snapshot, google_preflight,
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
        requested=unquote(url[len(expected+"/values/"):])
        a1_title,window=requested.rsplit("!",1)
        title=a1_title[1:-1].replace("''","'")
        assert kw["params"]["valueRenderOption"] == "FORMATTED_VALUE"
        assert window in {"A1:H1","A1:I1"}
        return Response({"range":requested,"values":self.values[title]})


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
        with self.assertRaises(AuditError):
            google_snapshot(GoogleReadonly(transport),source)
        self.assertEqual(len(transport.calls),0)
        preflight=google_preflight(GoogleReadonly(transport),source)
        self.assertEqual(preflight["status"],"requires_separate_wm_only_source")
        self.assertEqual(len(transport.calls),1)
        self.assertFalse(preflight["raw_collection_enabled"])
        snapshot={"version":1,"key":"jobs","spreadsheet_id":source.spreadsheet_id,
                  "identity":"verified_google_id","tabs":[{"title":title,"gid":source.approved_gid,
                  "values":rows,"formulas":rows}],"skipped":[]}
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
            google_preflight(GoogleReadonly(fake),source)

    def test_live_header_only_and_no_unknown_tab_requests(self):
        source=SOURCES["ledger"]
        title="ชีต1"
        header=["วันที่","ประเภท (รายรับ/รายจ่าย)","หมวดหมู่","รายการ","จำนวนเงิน (บาท)","เลขที่รายการ","ลิงก์สลิป (ถ้ามี)","หมายเหตุ"]
        tabs=[{"title":title,"sheetId":0,"gridProperties":{"rowCount":5,"columnCount":8}},
              {"title":"OTHER DATA","sheetId":123}]
        transport=FakeSheetsTransport(source,tabs,{title:[header]})
        result=google_preflight(GoogleReadonly(transport),source)
        self.assertEqual(result["status"],"header_verified_review_roles")
        self.assertEqual(result["matched_field_count"],8)
        self.assertEqual(len(transport.calls),2)
        self.assertNotIn("OTHER DATA",str(transport.calls))
        self.assertNotIn("เลขที่รายการ",json.dumps(result,ensure_ascii=False))
        self.assertFalse(result["production_enabled"])
        self.assertNotIn(source.spreadsheet_id,json.dumps(result))

    def test_hidden_registered_gid_and_extra_data_fail_closed(self):
        source=SOURCES["ledger"]
        transport=FakeSheetsTransport(source,[{"title":"ชีต1","sheetId":0,"hidden":True}],{})
        with self.assertRaises(AuditError):
            google_preflight(GoogleReadonly(transport),source)
        self.assertEqual(len(transport.calls),1)
        transport=FakeSheetsTransport(source,[{"title":"ชีต1","sheetId":0,"gridProperties":{"rowCount":5,"columnCount":8}}],{"ชีต1":[["header"],["private row"]]})
        with self.assertRaises(AuditError):
            google_preflight(GoogleReadonly(transport),source)

    def test_customers_never_read_rows_or_export_mixed_source(self):
        source=SOURCES["customers"]
        transport=FakeSheetsTransport(source,[{"title":"Lookup","sheetId":source.approved_gid}],{})
        result=google_preflight(GoogleReadonly(transport),source)
        self.assertEqual(result["status"],"requires_separate_wm_only_source")
        self.assertEqual(len(transport.calls),1)
        with self.assertRaises(AuditError):
            offline_snapshot(source,Path("mixed.xlsx"),source.spreadsheet_id)

    def test_document_preflight_uses_only_header_not_line_config(self):
        source=SOURCES["documents"]
        tabs=[{"title":"DocHeader","sheetId":0,"gridProperties":{"rowCount":10,"columnCount":26}},
              {"title":"DocItems","sheetId":100},
              {"title":"LineConfig","sheetId":101}]
        values={"DocHeader":[["วันที่","เลขที่เอกสาร","ประเภท","ชื่อลูกค้า","ยอดรวม","ยอดเต็มก่อนหักส่วนลด","หัก ณ ที่จ่าย","ยอดสุทธิ","ลิงก์ PDF"]]}
        transport=FakeSheetsTransport(source,tabs,values)
        result=google_preflight(GoogleReadonly(transport),source)
        self.assertEqual(result["status"],"header_verified_review_roles")
        self.assertEqual(len(transport.calls),2)
        self.assertNotIn("DocItems",str(transport.calls))
        self.assertNotIn("LineConfig",str(transport.calls))

    def test_wrong_or_missing_approved_gid_no_header_reads(self):
        source=SOURCES["ledger"]
        for tabs in ([{"title":"ชีต1","sheetId":99}], [{"title":"ชีต1","sheetId":0},{"title":"Duplicate","sheetId":0}]):
            with self.subTest(tabs=tabs):
                transport=FakeSheetsTransport(source,tabs,{})
                with self.assertRaises(AuditError):
                    google_preflight(GoogleReadonly(transport),source)
                self.assertEqual(len(transport.calls),1)

    def test_registered_title_changed_and_narrow_grid_no_header_reads(self):
        source=SOURCES["documents"]
        for props in ({"title":"NewTitle","sheetId":0,"gridProperties":{"rowCount":100,"columnCount":26}},
                      {"title":"DocHeader","sheetId":0,"gridProperties":{"rowCount":100,"columnCount":2}},
                      {"title":"LineConfig","sheetId":0,"gridProperties":{"rowCount":100,"columnCount":26}}):
            transport=FakeSheetsTransport(source,[props],{})
            with self.assertRaises(AuditError):
                google_preflight(GoogleReadonly(transport),source)
            self.assertEqual(len(transport.calls),1)

    def test_mismatched_header_response_range_refused(self):
        source=SOURCES["ledger"]
        class WrongRange(FakeSheetsTransport):
            def get(self,url,**kw):
                result=super().get(url,**kw)
                if "/values/" in url:
                    result.data["range"]="Other!A1:H1"
                return result
        transport=WrongRange(source,[{"title":"ชีต1","sheetId":0,"gridProperties":{"rowCount":5,"columnCount":8}}],{"ชีต1":[["header"]]})
        with self.assertRaises(AuditError):
            google_preflight(GoogleReadonly(transport),source)

    def test_direct_full_sheet_values_disabled(self):
        src=SOURCES["ledger"]
        fake=FakeSheetsTransport(src,[],{})
        with self.assertRaises(AuditError):
            GoogleReadonly(fake).values(src,"ชีต1","FORMULA")
        self.assertEqual(fake.calls,[])

    def test_offline_unregistered_visible_sheet_not_copied(self):
        import openpyxl
        src=SOURCES["ledger"]
        with tempfile.TemporaryDirectory() as td:
            file=Path(td)/"ledger.xlsx"
            book=openpyxl.Workbook();book.active.title="ชีต1"
            book.active.append(["วันที่","ประเภท","จำนวนเงิน","REF"])
            book.create_sheet("Unknown ledger")["A1"]="DO_NOT_COPY"
            book.save(file)
            snap=offline_snapshot(src,file,src.spreadsheet_id)
            self.assertEqual(len(snap["tabs"]),1)
            self.assertEqual(snap["skipped"][0]["reason"],"outside_explicit_offline_sheet_scope")
            self.assertNotIn("DO_NOT_COPY",json.dumps(snap))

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
