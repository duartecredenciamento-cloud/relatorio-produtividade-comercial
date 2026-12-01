import io, os, tempfile, unittest
from pathlib import Path
_TEST_DATA=tempfile.TemporaryDirectory(prefix="drive-roster-tests-")
os.environ["APPDATA_DIR"]=_TEST_DATA.name
import app_server
class Request:
 def __init__(self,value): self.value=value
 def execute(self): return {"files":self.value or []}
class Files:
 def __init__(self,items,payload=b""): self.items=items; self.payload=payload
 def list(self,**kwargs): return Request(self.items)
 def get_media(self,**kwargs): return self.payload
class Drive:
 def __init__(self,items,payload=b""): self.f=Files(items,payload)
 def files(self): return self.f
class Downloader:
 def __init__(self,buffer,request): self.buffer=buffer; self.request=request; self.done=False
 def next_chunk(self):
  if not self.done: self.buffer.write(self.request); self.done=True
  return None,self.done
def workbook_bytes():
 from openpyxl import Workbook
 w=Workbook(); w.active.append(["Cliente","Responsável"]); w.active.append(["Exemplo","Pessoa"])
 b=io.BytesIO(); w.save(b); w.close(); return b.getvalue()
def item(name="clientes_credenciamento_responsaveis.xlsx",fid="id1"):
 return {"id":fid,"name":name,"modifiedTime":"2026-12-01T12:00:00Z","size":"100","md5Checksum":"abc"}
class SyncTests(unittest.TestCase):
 def test_valid_roster_downloaded(self):
  with tempfile.TemporaryDirectory() as d:
   dest=Path(d)/"roster.xlsx"; data=workbook_bytes()
   self.assertTrue(app_server.sync_drive_responsibles(Drive([item()],data),Downloader,"folder",dest)["downloaded"])
   self.assertEqual(dest.read_bytes(),data)
 def test_exact_name_required_and_temp_ignored(self):
  with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(RuntimeError,"não encontrado"):
   app_server.sync_drive_responsibles(Drive([item("~$clientes_credenciamento_responsaveis.xlsx")]),Downloader,"folder",Path(d)/"r.xlsx")
 def test_invalid_download_keeps_old_file(self):
  with tempfile.TemporaryDirectory() as d:
   dest=Path(d)/"r.xlsx"; dest.write_bytes(b"safe")
   with self.assertRaisesRegex(RuntimeError,"validação"):
    app_server.sync_drive_responsibles(Drive([item()],b"not xlsx"),Downloader,"folder",dest)
   self.assertEqual(dest.read_bytes(),b"safe")
 def test_duplicate_files_fail_closed(self):
  with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(RuntimeError,"mais de um"):
   app_server.sync_drive_responsibles(Drive([item(),item(fid="id2")]),Downloader,"folder",Path(d)/"r.xlsx")
if __name__=="__main__": unittest.main()
