import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

_TEST_DATA = Path(tempfile.mkdtemp(prefix="duarte-auth-tests-"))
os.environ["APPDATA_DIR"] = str(_TEST_DATA)
import app_server


class AuthFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin_user = "admin_" + uuid.uuid4().hex[:10]
        cls.admin_password = uuid.uuid4().hex + uuid.uuid4().hex
        cls.invite_code = uuid.uuid4().hex + uuid.uuid4().hex
        cls.env = patch.dict(os.environ, {
            "DASHBOARD_USER": cls.admin_user,
            "DASHBOARD_PASSWORD": cls.admin_password,
            "DASHBOARD_INVITE_CODE": cls.invite_code,
            "DUARTE_NO_BROWSER": "1",
        })
        cls.env.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app_server.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.env.stop()
        shutil.rmtree(_TEST_DATA, ignore_errors=True)

    def request(self, method, path, body=None, cookie=None, https=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        if cookie:
            headers["Cookie"] = cookie
        if https:
            headers["X-Forwarded-Proto"] = "https"
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        payload = response.read()
        result = (response.status, dict(response.getheaders()), payload)
        conn.close()
        return result

    def test_exact_routes_and_private_apis(self):
        status, headers, _ = self.request("GET", "/")
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/login.html")
        for path in ("/login.html", "/assets/login.css", "/assets/login.js", "/assets/brand-logo.png"):
            with self.subTest(path=path):
                status, _, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
        status, headers, _ = self.request("GET", "/resumo.html")
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/login.html")
        for method, path, body in (
            ("GET", "/api/dashboard", None),
            ("GET", "/api/session", None),
            ("POST", "/api/refresh", {}),
            ("POST", "/api/responsibles", {"filename": "roster.xlsx", "content_base64": ""}),
            ("POST", "/api/marker", {"record_id": "x", "marked": "Sim"}),
            ("POST", "/api/goals", {"service": "CREDENCIAMENTO", "target": 1}),
        ):
            with self.subTest(method=method, path=path):
                status, _, _ = self.request(method, path, body)
                self.assertEqual(status, 401)

    def test_login_invalid_valid_panel_and_server_logout(self):
        status, _, payload = self.request("POST", "/api/login", {"username": self.admin_user, "password": "incorreta"})
        self.assertEqual(status, 401)
        self.assertIn("Usuário ou senha incorretos", payload.decode())
        status, headers, payload = self.request("POST", "/api/login", {"username": self.admin_user, "password": self.admin_password}, https=True)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["redirect"], "/painelgeral.html")
        set_cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Strict", set_cookie)
        self.assertIn("Secure", set_cookie)
        cookie = set_cookie.split(";", 1)[0]
        status, headers, _ = self.request("GET", "/", cookie=cookie)
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/painelgeral.html")
        status, headers, _ = self.request("GET", "/credenciamento.html", cookie=cookie)
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/painelgeral.html#credenciamento")
        status, headers, body = self.request("GET", "/login.html", cookie=cookie)
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/painelgeral.html")
        status, _, body = self.request("GET", "/painelgeral.html", cookie=cookie)
        self.assertEqual(status, 200)
        html = body.decode()
        for path in ("/assets/styles.css", "/assets/app.css", "/assets/data-service.js", "/assets/charts.js", "/assets/app.js", "/assets/brand-logo.png"):
            self.assertIn(path, html)
            asset_status, _, asset_body = self.request("GET", path, cookie=cookie)
            self.assertEqual(asset_status, 200)
            self.assertTrue(asset_body)
        status, _, body = self.request("GET", "/api/dashboard", cookie=cookie)
        self.assertEqual(status, 200)
        status, _, _ = self.request("POST", "/api/logout", cookie=cookie)
        self.assertEqual(status, 200)
        status, headers, _ = self.request("GET", "/painelgeral.html", cookie=cookie)
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/login.html")
        self.assertEqual(self.request("GET", "/api/dashboard", cookie=cookie)[0], 401)


    def test_admin_endpoints_are_role_protected_and_reset_is_one_time(self):
        status, headers, _ = self.request("POST", "/api/login", {"username": self.admin_user, "password": self.admin_password})
        self.assertEqual(status, 200)
        admin_cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.request("GET", "/api/admin/users", cookie=admin_cookie)[0], 200)
        export_status, export_headers, export_body = self.request("POST", "/api/admin/export.csv", {
            "title":"teste",
            "rows":[{"Cliente":"Clínica A","Valor":3},{"Cliente":"=HYPERLINK(\"x\")","Valor":4}]
        }, cookie=admin_cookie)
        self.assertEqual(export_status, 200)
        self.assertIn("text/csv", export_headers.get("Content-Type", ""))
        self.assertIn("'=HYPERLINK", export_body.decode("utf-8-sig"))
        status, _, admin_dashboard = self.request("GET", "/api/admin/dashboard?service=REAJUSTE", cookie=admin_cookie)
        self.assertEqual(status, 200)
        self.assertIn("kpis", json.loads(admin_dashboard))
        status, _, admin_html = self.request("GET", "/painelgeral.html", cookie=admin_cookie)
        self.assertIn("Dashboard geral", admin_html.decode("utf-8"))

        viewer = "viewer_" + uuid.uuid4().hex[:8]
        status, headers, _ = self.request("POST", "/api/register", {
            "username": viewer, "password": uuid.uuid4().hex + uuid.uuid4().hex,
            "inviteCode": self.invite_code
        })
        self.assertEqual(status, 201)
        viewer_cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, _, payload = self.request("GET", "/api/session", cookie=viewer_cookie)
        self.assertEqual(json.loads(payload)["role"], "Visualizador")
        self.assertEqual(self.request("GET", "/api/dashboard", cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("GET", "/api/admin/users", cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("POST", "/api/admin/export.csv", {"title":"teste","rows":[{"x":1}]}, cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("GET", "/api/admin/dashboard", cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("POST", "/api/responsibles", {"filename":"roster.xlsx","content_base64":"eA=="}, cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("POST", "/api/admin/user-action", {"username":viewer,"action":"role","role":"Admin"}, cookie=viewer_cookie)[0], 403)
        self.assertEqual(self.request("POST", "/api/admin/user-action", {"username":viewer,"action":"block"}, cookie=admin_cookie)[0], 200)
        self.assertEqual(self.request("GET", "/api/dashboard", cookie=viewer_cookie)[0], 401)

        created = "new_" + uuid.uuid4().hex[:8]
        status, _, payload = self.request("POST", "/api/admin/users", {"username":created}, cookie=admin_cookie)
        self.assertEqual(status, 201)
        token = json.loads(payload)["resetToken"]
        self.assertTrue(token)
        self.assertNotIn(token, app_server._ACCOUNTS_FILE.read_text(encoding="utf-8"))
        status, _, payload = self.request("POST", "/api/password/reset", {
            "username":created, "token":token, "newPassword":"SenhaSegura123!Nova"
        })
        self.assertEqual(status, 200)
        self.assertEqual(self.request("POST", "/api/password/reset", {
            "username":created, "token":token, "newPassword":"SenhaSegura123!Nova"
        })[0], 400)
        self.assertEqual(self.request("POST", "/api/admin/user-action", {
            "username":created, "action":"role", "role":"Admin"
        }, cookie=admin_cookie)[0], 200)
        status, headers, _ = self.request("POST", "/api/login", {"username":created, "password":"SenhaSegura123!Nova"})
        self.assertEqual(status, 200)
        created_cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.request("POST", "/api/admin/user-action", {
            "username":created, "action":"role", "role":"Visualizador"
        }, cookie=created_cookie)[0], 400)
        self.assertEqual(self.request("POST", "/api/admin/user-action", {
            "username":created, "action":"role", "role":"Visualizador"
        }, cookie=admin_cookie)[0], 200)

        reset2 = self.request("POST", "/api/admin/reset-password", {"username":created}, cookie=admin_cookie)
        token2 = json.loads(reset2[2])["resetToken"]
        self.assertEqual(self.request("POST", "/api/password/reset", {
            "username":created, "token":token2, "newPassword":"SenhaSegura456!Nova"
        })[0], 200)
        self.assertEqual(self.request("GET", "/api/dashboard", cookie=created_cookie)[0], 401)
        for log_path in (app_server._ADMIN_LOG, app_server._LOGIN_LOG):
            if log_path.exists():
                log_text = log_path.read_text(encoding="utf-8")
                self.assertNotIn(token, log_text)
                self.assertNotIn("SenhaSegura123!Nova", log_text)

        self.assertEqual(self.request("POST", "/api/admin/user-action", {
            "username":self.admin_user, "action":"role", "role":"Visualizador"
        }, cookie=admin_cookie)[0], 400)


    def test_viewer_html_does_not_render_admin_navigation(self):
        user = "viewhtml_" + uuid.uuid4().hex[:7]
        status, headers, _ = self.request("POST", "/api/register", {
            "username": user, "password": uuid.uuid4().hex + uuid.uuid4().hex,
            "inviteCode": self.invite_code
        })
        self.assertEqual(status, 201)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, _, body = self.request("GET", "/painelgeral.html", cookie=cookie)
        html = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertNotIn("Dashboard geral", html)
        self.assertNotIn("Painel Admin", html)

    def test_responsible_workbook_upload_validates_and_preserves_previous_file(self):
        import base64
        import tempfile
        from unittest.mock import patch
        from pathlib import Path
        source = Path(__file__).resolve().parents[1] / "dados" / "clientes_credenciamento_responsaveis.xlsx"
        content = source.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "official.xlsx"
            target.write_bytes(b"previous-valid-file")
            cfg = Path(folder) / "config.json"
            cfg.write_text(json.dumps({"responsibles_file": str(target)}), encoding="utf-8")
            old_roster = app_server.STORE.roster
            old_fp = app_server.STORE.roster_fp
            try:
                with patch.object(app_server, "CONFIG", cfg), patch.object(app_server.STORE, "rebuild"):
                    result = app_server.install_responsibles_upload({
                        "filename": "clientes_credenciamento_responsaveis.xlsx",
                        "content_base64": base64.b64encode(content).decode("ascii")
                    }, "admin-test")
                    self.assertEqual(result["rows"], 34)
                    self.assertEqual(app_server.read_responsibles(target)[0].shape[0], 34)
                    valid_bytes = target.read_bytes()
                    with self.assertRaises(ValueError):
                        app_server.install_responsibles_upload({
                            "filename": "arquivo-invalido.xlsx",
                            "content_base64": base64.b64encode(b"not-an-xlsx").decode("ascii")
                        }, "admin-test")
                    self.assertEqual(target.read_bytes(), valid_bytes)
                    target.write_bytes(b"previous-version")
                    with patch.object(app_server.STORE, "rebuild", side_effect=RuntimeError("rebuild failure")):
                        with self.assertRaises(RuntimeError):
                            app_server.install_responsibles_upload({
                                "filename": "clientes_credenciamento_responsaveis.xlsx",
                                "content_base64": base64.b64encode(content).decode("ascii")
                            }, "admin-test")
                    self.assertEqual(target.read_bytes(), b"previous-version")
            finally:
                app_server.STORE.roster = old_roster
                app_server.STORE.roster_fp = old_fp


    def test_admin_dashboard_filter_scope_supports_multi_values_and_timeline(self):
        import pandas as pd
        rows = pd.DataFrame([
            {"client":"Cliente A","responsible":"Larissa","status":"EM ANDAMENTO","supervisor":"SUP A","priority":"REAJUSTE","category":"OPERADORA","service":"REAJUSTE","operator":"Operadora X","client_code":"1","source":"Matriz","last_contact":pd.Timestamp("2026-11-05").date()},
            {"client":"Cliente B","responsible":"Karine","status":"CONCLUÍDO","supervisor":"SUP B","priority":"META REAJUSTE","category":"OPERADORA","service":"REAJUSTE","operator":"Operadora Y","client_code":"2","source":"Matriz","last_contact":pd.Timestamp("2026-10-05").date()},
            {"client":"Cliente C","responsible":"Larissa","status":"EM ANDAMENTO","supervisor":"SUP A","priority":"CREDENCIAMENTO","category":"PARCERIA","service":"CREDENCIAMENTO","operator":"Operadora Z","client_code":"3","source":"Matriz","last_contact":pd.Timestamp("2026-11-10").date()},
        ])
        result = app_server.filter_records(rows, {
            "client":["Cliente A","Cliente B"], "service":["REAJUSTE"],
            "timeline_mode":["month"], "timeline_value":["2026-11"]
        })
        self.assertEqual(result.client.tolist(), ["Cliente A"])

    def test_invite_required_and_account_password_is_hashed(self):
        user = "user_" + uuid.uuid4().hex[:10]
        password = uuid.uuid4().hex + uuid.uuid4().hex
        payload = {"username": user, "password": password, "inviteCode": "invalid"}
        with patch.dict(os.environ, {"DASHBOARD_INVITE_CODE": ""}):
            self.assertEqual(self.request("POST", "/api/register", payload)[0], 403)
        self.assertEqual(self.request("POST", "/api/register", payload)[0], 403)
        payload["inviteCode"] = self.invite_code
        status, headers, body = self.request("POST", "/api/register", payload)
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["redirect"], "/painelgeral.html")
        account_text = app_server._ACCOUNTS_FILE.read_text(encoding="utf-8")
        self.assertNotIn(password, account_text)
        self.assertNotIn(self.invite_code, account_text)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.request("GET", "/painelgeral.html", cookie=cookie)[0], 200)
        self.request("POST", "/api/logout", cookie=cookie)
        status, headers, _ = self.request("POST", "/api/login", {"username": user, "password": password})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("GET", "/painelgeral.html", cookie=headers["Set-Cookie"].split(";", 1)[0])[0], 200)


    def test_operator_provisioning_requires_password_change_and_scoped_session(self):
        status, headers, _ = self.request("POST", "/api/login", {
            "username": self.admin_user, "password": self.admin_password
        })
        self.assertEqual(status, 200)
        admin_cookie = headers["Set-Cookie"].split(";", 1)[0]
        temporary = "TempTeste@2027"
        status, _, body = self.request("POST", "/api/admin/provision-operators", {
            "temporaryPassword": temporary
        }, cookie=admin_cookie)
        self.assertEqual(status, 201)
        provision = json.loads(body)
        self.assertGreaterEqual(len(provision["created"]), 1)
        operator = provision["created"][0]
        accounts = app_server._load_accounts_for_admin()
        self.assertEqual(accounts[operator["username"]]["responsible"], operator["responsible"])
        self.assertTrue(accounts[operator["username"]]["must_change_password"])
        account_json = app_server._ACCOUNTS_FILE.read_text(encoding="utf-8")
        self.assertNotIn(temporary, account_json)

        status, headers, body = self.request("POST", "/api/login", {
            "username": operator["username"], "password": temporary
        })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["redirect"], "/primeiro-acesso.html")
        operator_cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.request("GET", "/primeiro-acesso.html", cookie=operator_cookie)[0], 200)
        status, _, body = self.request("GET", "/api/session", cookie=operator_cookie)
        self.assertTrue(json.loads(body)["mustChangePassword"])
        self.assertEqual(self.request("GET", "/api/dashboard", cookie=operator_cookie)[0], 403)

        status, _, body = self.request("POST", "/api/password/change", {
            "currentPassword": temporary, "newPassword": "MinhaNovaSenha@2027"
        }, cookie=operator_cookie)
        self.assertEqual(status, 200)
        status, _, body = self.request("GET", "/api/session", cookie=operator_cookie)
        self.assertFalse(json.loads(body)["mustChangePassword"])
        status, _, body = self.request("GET", "/api/dashboard", cookie=operator_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["responsibleScope"], operator["responsible"])

        old_hash = app_server._load_accounts_for_admin()[operator["username"]]["hash"]
        status, _, body = self.request("POST", "/api/admin/provision-operators", {
            "temporaryPassword": "OutraTemp@2027"
        }, cookie=admin_cookie)
        self.assertEqual(status, 201)
        self.assertEqual(app_server._load_accounts_for_admin()[operator["username"]]["hash"], old_hash)
        with app_server._accounts_lock:
            remaining = app_server._load_accounts_for_admin()
            for item in provision["created"]:
                remaining.pop(item["username"], None)
            app_server._save_accounts_for_admin(remaining)
        with app_server._sessions_lock:
            for token, session in list(app_server._sessions.items()):
                if session.get("username") in {x["username"] for x in provision["created"]}:
                    app_server._sessions.pop(token, None)

    def test_scoped_snapshot_does_not_reuse_global_cache_or_leak_other_clients(self):
        import pandas as pd
        from unittest.mock import patch
        store = app_server.DashboardStore()
        rows = []
        for client, responsible in (("Cliente A", "Responsável Alfa"), ("Cliente B", "Responsável Beta")):
            rows.append({
                "record_id": client, "client_code": client, "insurance_id": "", "client": client,
                "operator": "Operadora", "service": "REAJUSTE", "category": "OPERADORA",
                "priority": "REAJUSTE", "status": "EM ANDAMENTO", "responsible": responsible,
                "supervisor": "", "supervision_key": "CLIENTE:"+client, "last_contact": pd.Timestamp("2026-12-01").date(),
                "marker_status": "Revisar", "pending_class": "", "source": "Matriz "+client,
                "source_row": 2, "notes": "", "detail": "", "client_match": "Cadastro oficial"
            })
        store.records = pd.DataFrame(rows)
        store.file_status = [{"name":"Matriz Cliente B.xlsm","operator":"Operadora B","state":"Atualizada","rows":1,"error":"","warnings":[]}]
        empty_quality = pd.DataFrame(columns=["tipo","cliente","operadora","serviço","status","último_contato","fonte","detalhe"])
        with patch.object(app_server, "make_quality", return_value=empty_quality):
            full = store.snapshot({})
            self.assertEqual(len(full["processes"]), 2)
            scoped = store.snapshot({}, responsible_scope="Responsável Alfa")
        self.assertEqual([row["client"] for row in scoped["processes"]], ["Cliente A"])
        self.assertEqual(scoped["filterOptions"]["clients"], ["Cliente A"])
        self.assertEqual(scoped["fileStatus"], [])
        self.assertNotIn("Cliente B", json.dumps(scoped, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
