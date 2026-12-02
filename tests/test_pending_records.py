import unittest
from datetime import date, timedelta
import pandas as pd
from src.rules import pending_records
class PendingRecordTests(unittest.TestCase):
 def test_missing_contact_is_pending_but_completed_and_inactive_are_excluded(self):
  rows=pd.DataFrame([
   {"status":"Em andamento","marker_status":"Revisar","last_contact":None},
   {"status":"Concluído","marker_status":"Revisar","last_contact":date(2026,1,1)},
   {"status":"Cliente sem interesse","marker_status":"Revisar","last_contact":date(2026,1,1)},
  ])
  result=pending_records(rows,7,date(2026,1,20))
  self.assertEqual(result.status.tolist(),["Em andamento"])
  self.assertEqual(result.pending_class.tolist(),["META PENDENTE — DATA NÃO INFORMADA"])
if __name__=="__main__":unittest.main()
