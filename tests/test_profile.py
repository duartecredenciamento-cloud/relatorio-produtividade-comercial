import base64
import io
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

from PIL import Image

_TEST_DATA = Path(tempfile.mkdtemp(prefix="duarte-profile-tests-"))
os.environ["APPDATA_DIR"] = str(_TEST_DATA)
import app_server


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin_user = "admin_" + uuid.uuid4().hex[:10]
        cls.admin_password = uuid.uuid4().hex + uuid.uuid4().hex
        cls.env = patch.dict(os.environ, {"DASHBOARD_USER": cls.admin_user, "DASHBOARD_PASSWORD": cls.admin_password})
        cls.env.start()
        cls.profile_file_patch = patch.object(app_server, "_PROFILE_FILE", _TEST_DATA / "profiles.json")
        cls.profile_file_patch.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app_server.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(timeout=2)
        cls.profile_file_patch.stop(); cls.env.stop(); shutil.rmtree(_TEST_DATA, ignore_errors=True)

    def setUp(self):
        Path(app_server._PROFILE_FILE).unlink(missing_ok=True)

    def request(self, method, path, body=None, cookie=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if cookie: headers["Cookie"] = cookie
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = conn.getresponse(); payload = response.read(); status = response.status
        response_headers = dict(response.getheaders()); conn.close()
        return status, response_headers, payload

    def login(self, username, password):
        status, headers, _ = self.request("POST", "/api/login", {"username": username, "password": password})
        self.assertEqual(status, 200)
        return headers["Set-Cookie"].split(";", 1)[0]

    @staticmethod
    def photo_data(format="PNG", color=(25, 120, 220)):
        image = Image.new("RGB", (16, 16), color)
        buffer = io.BytesIO(); image.save(buffer, format=format)
        mime = "image/jpeg" if format == "JPEG" else "image/png"
        return f"data:{mime};base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    def test_profile_persists_per_authenticated_user_and_photo_remove_keeps_name(self):
        cookie = self.login(self.admin_user, self.admin_password)
        self.assertEqual(self.request("GET", "/api/profile")[0], 401)
        status, _, payload = self.request("GET", "/api/profile", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["displayName"], "Duarte")
        photo = self.photo_data()
        status, _, payload = self.request("POST", "/api/profile", {"displayName":"Duarte Gestão","photo":photo}, cookie)
        self.assertEqual(status, 200)
        saved = json.loads(payload)
        self.assertEqual(saved["displayName"], "Duarte Gestão")
        self.assertTrue(saved["photo"].startswith("data:image/png;base64,"))
        self.assertNotEqual(saved["photo"], photo)
        self.request("POST", "/api/logout", cookie=cookie)
        cookie = self.login(self.admin_user, self.admin_password)
        persisted = json.loads(self.request("GET", "/api/profile", cookie=cookie)[2])
        self.assertEqual(persisted, saved)
        profiles = json.loads(app_server._PROFILE_FILE.read_text(encoding="utf-8"))
        self.assertIn(self.admin_user, profiles)
        status, _, payload = self.request("POST", "/api/profile", {"displayName":"Duarte Gestão","photo":None,"removePhoto":True}, cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), {"displayName":"Duarte Gestão","photo":None})
        self.assertEqual(json.loads(self.request("GET", "/api/profile", cookie=cookie)[2])["displayName"], "Duarte Gestão")

    def test_photo_validation_rejects_mime_mismatch_corruption_and_oversize_without_overwriting(self):
        cookie = self.login(self.admin_user, self.admin_password)
        original = self.photo_data()
        good = {"displayName":"Perfil válido","photo":original}
        self.assertEqual(self.request("POST", "/api/profile", good, cookie)[0], 200)
        invalid = [
            {"displayName":"Tentativa","photo":"data:image/png;base64,"+base64.b64encode(b"not an image").decode()},
            {"displayName":"Tentativa","photo":self.photo_data("JPEG").replace("data:image/jpeg", "data:image/png")},
            {"displayName":"Tentativa","photo":"data:image/png;base64,"+base64.b64encode(b"x"*(2*1024*1024+1)).decode()},
        ]
        for body in invalid:
            with self.subTest(photo_size=len(body["photo"])):
                self.assertEqual(self.request("POST", "/api/profile", body, cookie)[0], 400)
                actual = json.loads(self.request("GET", "/api/profile", cookie=cookie)[2])
                self.assertEqual(actual["displayName"], "Perfil válido")
                self.assertIsNotNone(actual["photo"])

    def test_client_cannot_choose_target_user_and_login_identity_stays_unchanged(self):
        cookie = self.login(self.admin_user, self.admin_password)
        self.assertEqual(self.request("POST", "/api/profile", {"username":"another-user","displayName":"Meu nome","photo":None}, cookie)[0], 200)
        profiles = json.loads(app_server._PROFILE_FILE.read_text(encoding="utf-8"))
        self.assertIn(self.admin_user, profiles)
        self.assertNotIn("another-user", profiles)
        status, _, payload = self.request("GET", "/api/session", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["username"], self.admin_user)

    def test_profile_routes_require_session_and_panel_has_profile_controls(self):
        self.assertEqual(self.request("GET", "/api/profile")[0], 401)
        self.assertEqual(self.request("POST", "/api/profile", {"displayName":"Sem sessão","photo":None})[0], 401)
        cookie = self.login(self.admin_user, self.admin_password)
        status, _, body = self.request("GET", "/painelgeral.html", cookie=cookie)
        self.assertEqual(status, 200)
        html = body.decode("utf-8")
        self.assertIn("id=\"profileDialog\"", html)
        self.assertIn("/assets/profile.js", html)
        status, _, js = self.request("GET", "/assets/profile.js", cookie=cookie)
        self.assertEqual(status, 200); self.assertIn(b"/api/profile", js)


if __name__ == "__main__":
    unittest.main()
