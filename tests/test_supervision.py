import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_TEST_DATA = tempfile.TemporaryDirectory(prefix="duarte-supervision-tests-")
os.environ.setdefault("APPDATA_DIR", _TEST_DATA.name)
import app_server
from src.rules import supervision_key
from src.data_loader import read_matrix


class SupervisionTests(unittest.TestCase):
    def test_exact_options_and_shared_key_normalization(self):
        self.assertEqual(app_server.SUPERVISION_OPTIONS, ("ABRAÃO", "BETHANIA", "CRISTIANE", "OPERAÇÃO"))
        first = {"operator": "Operadora", "client_code": "100", "insurance_id": "ID", "client": "Clínica Ágil"}
        second = {"operator": " Operadora ", "client_code": "100", "insurance_id": "ID", "client": "Clinica Agil"}
        self.assertEqual(supervision_key(first), supervision_key(second))

    def test_matrix_supervision_header_is_read_without_writing_source(self):
        from openpyxl import Workbook, load_workbook
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"sample.xlsm"
            wb=Workbook();ws=wb.active;ws.title="FLUXO OPERACIONAL"
            ws.append(["CLIENTE","OPERADORA","CATEGORIA","PRIORIDADE","SUPERVISÃO","STATUS CREDENCIAMENTO","OPERADOR 1","ÚLT. CONTATO 1"])
            ws.append(["Cliente Teste","Plano Teste","Operadora","CREDENCIAMENTO","CRIS/BETHÂNIA - CRED","EM NEGOCIAÇÃO","Responsável A","01/11/2026"])
            wb.save(source);wb.close()
            parsed=read_matrix(source)
            self.assertEqual(parsed["records"][0]["source_supervisor"],"CRIS/BETHÂNIA - CRED")
            check=load_workbook(source,read_only=True,data_only=True);self.assertEqual(check["FLUXO OPERACIONAL"]["E2"].value,"CRIS/BETHÂNIA - CRED");check.close()

    def test_persistence_recovery_update_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "supervisoes_manuais.csv"
            store = app_server.DashboardStore()
            with patch.object(app_server, "SUPERVISIONS", target), patch.object(store, "rebuild") as rebuild:
                store.save_supervision("cliente-teste", "ABRAÃO")
                self.assertIn("ABRAÃO", target.read_text(encoding="utf-8-sig"))
                store.save_supervision("cliente-teste", "CRISTIANE")
                persisted = target.read_text(encoding="utf-8-sig")
                self.assertIn("CRISTIANE", persisted)
                self.assertNotIn("ABRAÃO", persisted)
                with self.assertRaises(ValueError):
                    store.save_supervision("cliente-teste", "OUTRA OPÇÃO")
                store.save_supervision("cliente-teste", "")
                self.assertEqual(target.read_text(encoding="utf-8-sig").strip(), "supervision_key,supervisor")
                self.assertEqual(rebuild.call_count, 3)


if __name__ == "__main__":
    unittest.main()
