import base64, io, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from openpyxl import Workbook
_TEST_DATA=tempfile.TemporaryDirectory(prefix="roster-upload-tests-")
os.environ["APPDATA_DIR"]=_TEST_DATA.name
import app_server

def workbook_bytes(rows=(("Cliente","Responsável","Prioridade"),("Clínica Teste","Pessoa","Todas as prioridades"))):
 w=Workbook();ws=w.active;ws.title="Clientes e responsáveis"
 for row in rows: ws.append(row)
 out=io.BytesIO();w.save(out);w.close();return out.getvalue()
class RosterUploadTests(unittest.TestCase):
 def payload(self,data=None,name="responsaveis.xlsx"): return {"filename":name,"content_base64":base64.b64encode(data if data is not None else workbook_bytes()).decode()}
 def test_valid_file_replaces_and_loads_roster(self):
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"RESPONSIBLES_FILE":str(Path(d)/"roster.xlsx")}):
   result=app_server.install_responsibles_upload(self.payload())
   self.assertTrue(result["ok"]);self.assertEqual(result["rows"],1);self.assertTrue((Path(d)/"roster.xlsx").is_file())
 def test_invalid_file_preserves_previous(self):
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"RESPONSIBLES_FILE":str(Path(d)/"roster.xlsx")}):
   target=Path(d)/"roster.xlsx";target.write_bytes(b"previous")
   with self.assertRaises(ValueError):app_server.install_responsibles_upload(self.payload(b"not xlsx"))
   self.assertEqual(target.read_bytes(),b"previous")
 def test_rejects_conflicting_responsibles_and_wrong_extension(self):
  conflict=workbook_bytes((("Cliente","Responsável","Prioridade"),("Clínica X","Ana","REAJUSTE"),("Clinica X","Bia","REAJUSTE")))
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"RESPONSIBLES_FILE":str(Path(d)/"roster.xlsx")}):
   with self.assertRaisesRegex(ValueError,"conflitantes"):app_server.install_responsibles_upload(self.payload(conflict))
   with self.assertRaisesRegex(ValueError,".xlsx"):app_server.install_responsibles_upload(self.payload(name="cadastro.xls"))
if __name__=="__main__":unittest.main()
