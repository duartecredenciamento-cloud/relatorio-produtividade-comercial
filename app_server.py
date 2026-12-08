from __future__ import annotations

from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlparse
import base64
import binascii
import csv
import gzip
import hmac
import hashlib
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
import webbrowser
import zipfile
from http.cookies import SimpleCookie

import pandas as pd

from src.data_loader import (de_duplicate, list_matrix_files, read_aliases, read_manual_csv,
                             read_matrix, read_responsibles, stable_fingerprint)
from src.rules import (SERVICES, add_responsible, calculate_pending, classify_indicator_records,
                       supervision_key,
                       is_active, is_inactive, is_completed, is_card_or_partnership, make_quality,
                       canonical_responsible_name, norm_key, norm_text, pending_records, service_summary)

BASE = Path(__file__).resolve().parent
DATA = BASE / "dados"
APPDATA = Path(os.environ.get("APPDATA_DIR", str(BASE / "appdata")))
APPDATA.mkdir(parents=True, exist_ok=True)
LOG = APPDATA / "atualizacoes.log"
MARKERS = APPDATA / "marcacoes_manuais.csv"
SUPERVISIONS = APPDATA / "supervisoes_manuais.csv"
SUPERVISION_OPTIONS = ("ABRAÃO", "BETHANIA", "CRISTIANE", "OPERAÇÃO")
ALIASES = BASE / "aliases.csv"
CONFIG = BASE / "config.json"

logger = logging.getLogger("duarte_produtividade")
logger.setLevel(logging.INFO)
if not logger.handlers:
    h = logging.FileHandler(LOG, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(h)
    try:
        LOG.chmod(0o600)
    except OSError:
        pass

DEFAULT_CONFIG = {
    "matrices_dir": "dados/matrizes",
    "responsibles_file": "dados/clientes_credenciamento_responsaveis.xlsx",
    "refresh_seconds": 60,
    "pending_days": 7,
    "pending_red_days": 10,
    "stale_contact_days": 7,
    "adjustment_period_months": 12,
    "adjustment_warning_days": 60,
    "listen_on_lan": False,
    "port": 8765,
}


_DRIVE_SCOPE = ["https://www.googleapis.com/auth/drive.readonly"]
_drive_sync_lock = threading.Lock()
_last_drive_sync = 0.0
_SESSION_COOKIE = "duarte_session"
_SESSION_TTL = 8 * 60 * 60
_sessions = {}
_sessions_lock = threading.RLock()
_login_attempts = {}
_login_attempts_lock = threading.Lock()
_accounts_lock = threading.RLock()
_ACCOUNTS_FILE = APPDATA / "accounts.json"
_PASSWORD_ITERATIONS = 310_000

_ADMIN_LOG = APPDATA / "auditoria_admin.jsonl"
_LOGIN_LOG = APPDATA / "logins.jsonl"
_RESET_TOKENS = {}
_RESET_LOCK = threading.RLock()


def _append_private_log(path: Path, event: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False, default=str)
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(line + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _audit(action: str, actor: str, target: str = "", detail: str = ""):
    _append_private_log(_ADMIN_LOG, {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "action": action, "actor": actor, "target": target, "detail": detail[:300]
    })


def _login_event(username: str, success: bool, reason: str = "", ip: str = ""):
    _append_private_log(_LOGIN_LOG, {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "username": username[:128], "result": "success" if success else "failure",
        "reason": reason[:100]
    })


def _new_password_record(password: str) -> dict:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS)
    return {"salt": salt.hex(), "hash": digest.hex(), "iterations": _PASSWORD_ITERATIONS}


def _password_record_matches(stored: dict, password: str) -> bool:
    try:
        salt = bytes.fromhex(stored["salt"])
        expected = bytes.fromhex(stored["hash"])
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(stored["iterations"]))
        return hmac.compare_digest(actual, expected)
    except (KeyError, TypeError, ValueError):
        return False


def complete_first_access(body: dict, ip: str, secure: bool):
    username = str(body.get("username", "")).strip()[:256]
    temporary_password = str(body.get("temporaryPassword", ""))[:1024]
    password = str(body.get("newPassword", ""))
    confirmation = str(body.get("confirmPassword", ""))
    now = time.time()
    if _rate_limited_login(ip, now):
        raise ValueError("Muitas tentativas. Aguarde 15 minutos e tente novamente.")
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("A nova senha precisa ter pelo menos 12 caracteres.")
    if not hmac.compare_digest(password, confirmation):
        raise ValueError("A confirmação da nova senha não confere.")
    if temporary_password and hmac.compare_digest(temporary_password, password):
        raise ValueError("A nova senha precisa ser diferente da senha temporária.")
    with _accounts_lock:
        accounts = _load_accounts_for_admin()
        actual = next((key for key in accounts if key.casefold() == username.casefold()), None)
        account = accounts.get(actual, {}) if actual else {}
        if (not actual or account.get("disabled", False) or
                not account.get("must_change_password", False) or
                not _password_record_matches(account, temporary_password)):
            _failed_login_attempt(ip, now)
            _login_event(username, False, "primeiro acesso inválido", ip)
            raise ValueError("Usuário ou senha temporária incorretos, ou primeiro acesso já concluído.")
        account.update(_new_password_record(password))
        account["must_change_password"] = False
        account["password_changed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _save_accounts_for_admin(accounts)
    with _login_attempts_lock:
        _login_attempts.pop(ip, None)
    _login_event(actual, True, "primeiro acesso; senha alterada", ip)
    token = secrets.token_urlsafe(32)
    with _sessions_lock:
        _sessions[token] = {"expires": now + _SESSION_TTL, "username": actual}
    secure_attr = "; Secure" if secure else ""
    cookie = f"{_SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={_SESSION_TTL}{secure_attr}"
    return {"ok": True, "redirect": "/painelgeral.html"}, cookie


def _rate_limited_login(ip: str, now: float) -> bool:
    with _login_attempts_lock:
        attempts = [stamp for stamp in _login_attempts.get(ip, []) if now - stamp < 900]
        _login_attempts[ip] = attempts
        return len(attempts) >= 10


def _failed_login_attempt(ip: str, now: float):
    with _login_attempts_lock:
        _login_attempts.setdefault(ip, []).append(now)


def sync_drive_matrices(force=False):
    """Mirror .xlsm files from one Google Drive folder into MATRICES_DIR.

    Drive sync is opt-in: without both environment variables, local behavior is unchanged.
    """
    global _last_drive_sync
    folder_id = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    service_account_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not folder_id and not service_account_json:
        return None
    if not folder_id or not service_account_json:
        raise RuntimeError("Configure GOOGLE_DRIVE_FOLDER_ID e GOOGLE_SERVICE_ACCOUNT_JSON juntos.")

    try:
        interval = max(60, int(os.environ.get("DRIVE_SYNC_SECONDS", "900")))
    except ValueError as exc:
        raise RuntimeError("DRIVE_SYNC_SECONDS precisa ser um número de segundos.") from exc

    with _drive_sync_lock:
        now = time.monotonic()
        if not force and _last_drive_sync and now - _last_drive_sync < interval:
            return {"enabled": True, "synced": False, "count": None}

        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseDownload
        except ImportError as exc:
            raise RuntimeError("Dependências Google ausentes; instale o requirements.txt atualizado.") from exc

        try:
            credentials_info = json.loads(service_account_json)
            credentials = service_account.Credentials.from_service_account_info(
                credentials_info, scopes=_DRIVE_SCOPE
            )
        except Exception as exc:
            raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON inválido ou incompleto.") from exc

        drive = build("drive", "v3", credentials=credentials, cache_discovery=False)
        remote_files = []
        page_token = None
        query = f"'{folder_id}' in parents and trashed = false"
        while True:
            response = drive.files().list(
                q=query,
                pageSize=1000,
                pageToken=page_token,
                fields="nextPageToken,files(id,name,mimeType,modifiedTime,size,md5Checksum)",
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
            ).execute()
            for item in response.get("files", []):
                name = str(item.get("name", ""))
                if item.get("mimeType") == "application/vnd.google-apps.folder":
                    continue
                if name.startswith("~$") or Path(name).suffix.casefold() != ".xlsm":
                    continue
                # Files are intentionally kept directly inside the shared folder.
                if Path(name).name != name or name in {".", ".."} or "/" in name or "\\" in name:
                    raise RuntimeError("A pasta do Drive contém um nome de arquivo inválido.")
                remote_files.append(item)
            page_token = response.get("nextPageToken")
            if not page_token:
                break

        if not remote_files:
            raise RuntimeError("A pasta do Google Drive não contém matrizes .xlsm acessíveis.")
        folded_names = [str(f["name"]).casefold() for f in remote_files]
        if len(folded_names) != len(set(folded_names)):
            raise RuntimeError("Há nomes de matrizes repetidos na pasta do Drive; renomeie-os antes da sincronização.")

        root = resolve(load_config()["matrices_dir"])
        root.mkdir(parents=True, exist_ok=True)
        state_path = APPDATA / "drive_sync_state.json"
        try:
            old_state = json.loads(state_path.read_text(encoding="utf-8"))
            old_files = old_state.get("files", {}) if isinstance(old_state, dict) else {}
        except (OSError, ValueError, TypeError):
            old_files = {}
        new_files = {}
        current_ids = {str(item["id"]) for item in remote_files}
        downloaded = 0

        for item in remote_files:
            file_id = str(item["id"])
            name = str(item["name"])
            destination = root / name
            metadata = {
                "name": name,
                "modifiedTime": item.get("modifiedTime", ""),
                "size": str(item.get("size", "")),
                "md5Checksum": item.get("md5Checksum", ""),
            }
            previous = old_files.get(file_id, {})
            if previous == metadata and destination.is_file() and destination.stat().st_size > 0:
                new_files[file_id] = metadata
                continue

            request = drive.files().get_media(fileId=file_id, supportsAllDrives=True)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            content = buffer.getvalue()
            if not content:
                raise RuntimeError("Uma matriz foi baixada vazia; os dados atuais foram preservados.")
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as workbook:
                    if workbook.testzip() is not None:
                        raise ValueError("arquivo XLSM danificado")
            except Exception as exc:
                raise RuntimeError("Uma matriz não passou na validação; os dados atuais foram preservados.") from exc

            temporary = destination.with_name(destination.name + ".drive-part")
            temporary.write_bytes(content)
            os.replace(temporary, destination)
            new_files[file_id] = metadata
            downloaded += 1

        # Remove only files previously managed by this integration and removed from Drive.
        for removed_id, old_metadata in old_files.items():
            if removed_id in current_ids or not isinstance(old_metadata, dict):
                continue
            old_name = str(old_metadata.get("name", ""))
            old_path = root / old_name
            if old_path.parent.resolve() == root.resolve() and old_path.suffix.casefold() == ".xlsm":
                try:
                    old_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Não foi possível remover uma matriz removida do Drive.")

        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_tmp = state_path.with_name(state_path.name + ".tmp")
        state_tmp.write_text(json.dumps({"files": new_files}, ensure_ascii=False), encoding="utf-8")
        os.replace(state_tmp, state_path)
        _last_drive_sync = time.monotonic()
        logger.info("SINCRONIZAÇÃO GOOGLE DRIVE | matrizes=%s | baixadas=%s", len(remote_files), downloaded)
        return {"enabled": True, "synced": True, "count": len(remote_files), "downloaded": downloaded}

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except Exception as exc:
        logger.warning("Configuração inválida; usando parâmetros padrão (%s).", type(exc).__name__)
    if os.environ.get("MATRICES_DIR"):
        cfg["matrices_dir"] = os.environ["MATRICES_DIR"]
    if os.environ.get("RESPONSIBLES_FILE"):
        cfg["responsibles_file"] = os.environ["RESPONSIBLES_FILE"]
    cfg["refresh_seconds"] = max(15, int(cfg.get("refresh_seconds", 60)))
    cfg["pending_days"] = max(0, int(cfg.get("pending_days", 7)))
    cfg["pending_red_days"] = max(cfg["pending_days"], int(cfg.get("pending_red_days", 10)))
    cfg["stale_contact_days"] = max(0, int(cfg.get("stale_contact_days", 7)))
    cfg["port"] = max(1024, min(65535, int(cfg.get("port", 8765))))
    return cfg

def install_responsibles_upload(payload: dict, actor: str = "administrador") -> dict:
    """Validate and transactionally replace the private responsible roster."""
    filename = str(payload.get("filename", "")).strip()
    if Path(filename).name != filename or Path(filename).suffix.casefold() != ".xlsx":
        raise ValueError("Selecione uma planilha .xlsx válida.")
    encoded = str(payload.get("content_base64", ""))
    if not encoded or len(encoded) > 7_000_000:
        raise ValueError("A planilha está vazia ou excede o limite de 5 MB.")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("O conteúdo recebido não é uma planilha válida.") from exc
    if not content or len(content) > 5 * 1024 * 1024:
        raise ValueError("A planilha está vazia ou excede o limite de 5 MB.")
    target = resolve(load_config()["responsibles_file"])
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".upload.tmp.xlsx")
    rollback = target.with_name(target.name + ".rollback.tmp.xlsx")
    previous_bytes = target.read_bytes() if target.is_file() else None
    previous_roster = STORE.roster
    previous_fp = STORE.roster_fp
    replaced = False
    try:
        temporary.write_bytes(content)
        try:
            with zipfile.ZipFile(temporary) as workbook:
                members = workbook.infolist()
                if len(members) > 500 or sum(item.file_size for item in members) > 50 * 1024 * 1024:
                    raise ValueError("A estrutura compactada da planilha excede os limites de segurança.")
                if "[Content_Types].xml" not in workbook.namelist() or "xl/workbook.xml" not in workbook.namelist():
                    raise ValueError("O arquivo não tem a estrutura interna de uma planilha .xlsx.")
                if workbook.testzip() is not None:
                    raise ValueError("O arquivo .xlsx está danificado.")
                if any(item.file_size > 15 * 1024 * 1024 for item in members):
                    raise ValueError("A planilha contém um componente interno acima do limite permitido.")
            roster, _ = read_responsibles(temporary)
        except Exception as exc:
            if isinstance(exc, ValueError) and str(exc).startswith(("A estrutura", "O arquivo", "A planilha contém")):
                raise
            raise ValueError("A planilha não pôde ser lida ou não tem os cabeçalhos esperados.") from exc
        if roster.empty:
            raise ValueError("A planilha não contém associações válidas de Cliente, Responsável e Prioridade.")
        from src.rules import norm_key, norm_text
        grouped = roster.groupby([roster.client.map(norm_key), roster.priority.map(norm_text)])
        for _, group in grouped:
            if group.responsible.map(norm_key).nunique() > 1:
                raise ValueError("A planilha contém responsáveis conflitantes para o mesmo cliente e prioridade.")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, target)
        replaced = True
        STORE.roster = roster
        stat = target.stat()
        STORE.roster_fp = (stat.st_size, stat.st_mtime_ns)
        STORE.rebuild()
        with STORE.lock:
            STORE.snapshot_cache = None
        logger.info("Cadastro de responsáveis atualizado por administrador; linhas=%s.", len(roster))
        _audit("PLANILHA ATUALIZADA", actor, filename, f"linhas válidas={len(roster)}")
        return {"ok": True, "rows": len(roster), "filename": filename}
    except Exception:
        if replaced:
            try:
                if previous_bytes is None:
                    target.unlink(missing_ok=True)
                else:
                    rollback.write_bytes(previous_bytes)
                    try: os.chmod(rollback, 0o600)
                    except OSError: pass
                    os.replace(rollback, target)
                STORE.roster = previous_roster
                STORE.roster_fp = previous_fp
                with STORE.lock:
                    STORE.snapshot_cache = None
            except OSError:
                logger.exception("Falha ao restaurar o cadastro anterior após erro na atualização.")
        raise
    finally:
        for path in (temporary, rollback):
            try: path.unlink(missing_ok=True)
            except OSError: pass



def _load_accounts_for_admin():
    with _accounts_lock:
        data = json.loads(_ACCOUNTS_FILE.read_text(encoding="utf-8")) if _ACCOUNTS_FILE.exists() else {}
    if not isinstance(data, dict):
        raise RuntimeError("Cadastro de usuários inválido.")
    return data


def _save_accounts_for_admin(accounts):
    tmp = _ACCOUNTS_FILE.with_name(_ACCOUNTS_FILE.name + ".tmp")
    tmp.write_text(json.dumps(accounts, ensure_ascii=False), encoding="utf-8")
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, _ACCOUNTS_FILE)


def admin_users_payload(handler):
    accounts = _load_accounts_for_admin()
    env_admin = os.environ.get("DASHBOARD_USER", "")
    rows = []
    if env_admin:
        rows.append({"username": env_admin, "role": "Admin", "status": "Ativa", "source": "Railway",
                     "operatorName": "", "mustChangePassword": False})
    for username, account in accounts.items():
        rows.append({"username": username, "role": account.get("role", "Visualizador"),
                     "status": "Bloqueada" if account.get("disabled", False) else "Ativa",
                     "source": "Cadastro", "operatorName": str(account.get("operator_name", "")),
                     "mustChangePassword": bool(account.get("must_change_password", False))})
    return {"users": rows, "loginLogs": _read_json_lines(_LOGIN_LOG, 100),
            "adminLogs": _read_json_lines(_ADMIN_LOG, 100)}


def _admin_export_csv(body):
    title = str(body.get("title", "exportacao")).strip()[:80] or "exportacao"
    rows = body.get("rows")
    if not isinstance(rows, list) or len(rows) > 50000:
        raise ValueError("Conjunto de exportação inválido ou muito grande.")
    if not rows:
        raise ValueError("Não há dados disponíveis para exportar.")
    keys = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Formato de dados inválido para exportação.")
        for key in row:
            key = str(key)[:120]
            if key not in keys:
                keys.append(key)
    if not keys or len(keys) > 50:
        raise ValueError("A exportação excede o limite de colunas.")
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator=chr(13) + chr(10))
    writer.writerow(keys)
    for row in rows:
        values = []
        for key in keys:
            value = row.get(key, "")
            text = "" if value is None else str(value)
            if len(text) > 20000:
                text = text[:20000]
            if text.lstrip().startswith(("=", "+", "-", "@", chr(9), chr(13))):
                text = "'" + text
            values.append(text)
        writer.writerow(values)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_")[:50] or "exportacao"
    return buffer.getvalue().encode("utf-8"), f"{safe_name}.csv"

def _read_json_lines(path, limit=100):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            item = json.loads(line)
            out.append(item)
        except (ValueError, TypeError):
            continue
    return list(reversed(out))


def admin_create_user(body, actor):
    username = str(body.get("username", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,31}", username):
        raise ValueError("O usuário deve ter de 3 a 32 caracteres válidos.")
    if username.casefold() == os.environ.get("DASHBOARD_USER", "").casefold():
        raise ValueError("Usuário reservado à conta administradora inicial.")
    with _accounts_lock:
        accounts = _load_accounts_for_admin()
        if any(existing.casefold() == username.casefold() for existing in accounts):
            raise ValueError("Já existe uma conta com esse usuário.")
        accounts[username] = {**_new_password_record(secrets.token_urlsafe(32)),
                              "role": "Visualizador", "disabled": False,
                              "must_change_password": True,
                              "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
        _save_accounts_for_admin(accounts)
    token = secrets.token_urlsafe(32)
    with _RESET_LOCK:
        _RESET_TOKENS[hashlib.sha256(token.encode()).hexdigest()] = {
            "username": username, "expires": time.time() + 1800
        }
    _audit("USUÁRIO CRIADO", actor, username, "Perfil inicial: Visualizador; token de definição de senha emitido")
    return {"ok": True, "username": username, "resetToken": token, "expiresInMinutes": 30}


def admin_user_action(body, actor):
    username = str(body.get("username", "")).strip()
    action = str(body.get("action", "")).strip()
    env_admin = os.environ.get("DASHBOARD_USER", "")
    if not username or username.casefold() == env_admin.casefold():
        raise ValueError("A conta administradora inicial é gerenciada pelas variáveis privadas do serviço.")
    with _accounts_lock:
        accounts = _load_accounts_for_admin()
        account = next((v for k, v in accounts.items() if k.casefold() == username.casefold()), None)
        actual = next((k for k in accounts if k.casefold() == username.casefold()), None)
        if account is None:
            raise ValueError("Usuário não encontrado.")
        if action == "role":
            role = str(body.get("role", ""))
            if role not in {"Admin", "Visualizador"}:
                raise ValueError("Perfil inválido.")
            if role == "Visualizador" and actual.casefold() == actor.casefold():
                raise ValueError("Você não pode remover o próprio acesso administrativo.")
            if role == "Visualizador" and account.get("role") == "Admin":
                admins = int(bool(os.environ.get("DASHBOARD_USER"))) + sum(1 for v in accounts.values() if v.get("role") == "Admin" and not v.get("disabled", False))
                if admins <= 1:
                    raise ValueError("Não é possível remover o último administrador ativo.")
            account["role"] = role
        elif action in {"block", "unblock"}:
            if action == "block" and actual.casefold() == actor.casefold():
                raise ValueError("Você não pode bloquear a própria conta.")
            if action == "block" and account.get("role") == "Admin":
                admins = int(bool(os.environ.get("DASHBOARD_USER"))) + sum(1 for v in accounts.values() if v.get("role") == "Admin" and not v.get("disabled", False))
                if admins <= 1:
                    raise ValueError("Não é possível bloquear o último administrador ativo.")
            account["disabled"] = action == "block"
        else:
            raise ValueError("Ação administrativa inválida.")
        _save_accounts_for_admin(accounts)
    _audit("PERFIL ALTERADO" if action == "role" else ("CONTA BLOQUEADA" if action == "block" else "CONTA DESBLOQUEADA"),
           actor, actual, f"ação={action}; perfil={account.get('role')}")
    return {"ok": True}


def admin_provision_operators(body, actor):
    """Create missing viewer accounts from the official roster; never reset existing credentials."""
    password = str(body.get("initialPassword", ""))
    confirmation = str(body.get("confirmPassword", ""))
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("A senha temporária precisa ter pelo menos 12 caracteres.")
    if not hmac.compare_digest(password, confirmation):
        raise ValueError("A confirmação da senha temporária não confere.")
    with STORE.lock:
        roster = STORE.roster.copy()
    if roster.empty or "responsible" not in roster.columns:
        raise ValueError("O cadastro oficial de responsáveis ainda não foi carregado.")
    names = {}
    for raw_name in roster.responsible.astype(str):
        display = canonical_responsible_name(raw_name.strip())
        key = norm_key(display)
        if not key or key in {norm_key("Responsável não identificado"), norm_key("TODOS OS CLIENTES")}:
            continue
        names.setdefault(key, display)
    if not names:
        raise ValueError("A planilha não contém responsáveis para provisionar.")
    created, existing, conflicts = [], [], []
    admin_name = os.environ.get("DASHBOARD_USER", "")
    with _accounts_lock:
        accounts = _load_accounts_for_admin()
        occupied = {str(key).casefold(): key for key in accounts}
        if admin_name:
            occupied[admin_name.casefold()] = admin_name
        candidates = {}
        for key, display in sorted(names.items(), key=lambda item: item[1].casefold()):
            username = key.casefold()
            if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,31}", username):
                conflicts.append({"operatorName": display, "reason": "Nome não gera um usuário válido."})
                continue
            if username in candidates and norm_key(candidates[username]) != key:
                conflicts.append({"operatorName": display, "reason": "Conflito ao gerar usuário."})
                continue
            candidates[username] = display
        for username, display in candidates.items():
            actual_key = occupied.get(username.casefold())
            if actual_key:
                account = accounts.get(actual_key, {})
                if norm_key(account.get("operator_name", "")) == norm_key(display):
                    existing.append({"username": actual_key, "operatorName": display})
                else:
                    conflicts.append({"operatorName": display, "username": actual_key,
                                      "reason": "O usuário já está cadastrado para outra conta."})
                continue
            accounts[username] = {**_new_password_record(password), "role": "Visualizador",
                                  "disabled": False, "operator_name": display,
                                  "must_change_password": True,
                                  "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
            occupied[username.casefold()] = username
            created.append({"username": username, "operatorName": display})
        if created:
            _save_accounts_for_admin(accounts)
    if created:
        _audit("ACESSOS DE OPERADORES CRIADOS", actor, "", f"contas criadas={len(created)}; já existentes={len(existing)}; conflitos={len(conflicts)}")
    return {"ok": True, "created": created, "existing": existing, "conflicts": conflicts}


def admin_start_reset(body, actor):
    username = str(body.get("username", "")).strip()
    if not username or username.casefold() == os.environ.get("DASHBOARD_USER", "").casefold():
        raise ValueError("A conta inicial deve ter a senha alterada nas configurações privadas do serviço.")
    accounts = _load_accounts_for_admin()
    actual = next((k for k in accounts if k.casefold() == username.casefold()), None)
    if not actual:
        raise ValueError("Usuário não encontrado.")
    token = secrets.token_urlsafe(32)
    with _RESET_LOCK:
        _RESET_TOKENS[hashlib.sha256(token.encode()).hexdigest()] = {
            "username": actual, "expires": time.time() + 1800
        }
    _audit("RESET DE SENHA INICIADO", actor, actual, "Token temporário emitido; validade de 30 minutos")
    return {"ok": True, "username": actual, "resetToken": token, "expiresInMinutes": 30}


def complete_password_reset(body):
    username = str(body.get("username", "")).strip()
    token = str(body.get("token", ""))
    password = str(body.get("newPassword", ""))
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("A nova senha precisa ter pelo menos 12 caracteres.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _RESET_LOCK:
        record = _RESET_TOKENS.pop(digest, None)
    if not record or record["expires"] < time.time() or record["username"].casefold() != username.casefold():
        raise ValueError("Token inválido ou expirado.")
    with _accounts_lock:
        accounts = _load_accounts_for_admin()
        actual = next((k for k in accounts if k.casefold() == username.casefold()), None)
        if not actual:
            raise ValueError("Usuário não encontrado.")
        accounts[actual].update(_new_password_record(password))
        accounts[actual]["must_change_password"] = False
        _save_accounts_for_admin(accounts)
    with _sessions_lock:
        for session_token, session in list(_sessions.items()):
            if str(session.get("username", "")).casefold() == username.casefold():
                _sessions.pop(session_token, None)
    _audit("SENHA REDEFINIDA", "fluxo de token", username, "Senha atualizada; sessões anteriores revogadas")

    return {"ok": True}


def resolve(value):
    p = Path(str(value).strip().strip('"'))
    return p if p.is_absolute() else (BASE / p).resolve()

def iso(value):
    if value is None or value == "" or pd.isna(value):
        return None
    try:
        return pd.Timestamp(value).date().isoformat()
    except Exception:
        return None

def empty_records():
    return pd.DataFrame(columns=["record_id","client_code","client","insurance_id","operator","category","priority","source","source_row","service","status","service_operator_source","last_contact","detail","notes","marker_status","marker_evidence","contract_date","last_adjustment","responsible","client_match","source_supervisor","supervisor","supervision_key"])

class DashboardStore:
    def __init__(self):
        self.lock = threading.RLock()
        self.matrix_cache = {}
        self.records = empty_records()
        self.roster = pd.DataFrame()
        self.roster_fp = None
        self.file_status = []
        self.last_success = None
        self.last_message = "Aguardando a primeira leitura."
        self.last_error = ""
        self.duplicate_count = 0
        self.last_date_rebuild = None
        self.refreshing = False
        self.snapshot_cache = None

    def refresh(self, force=False):
        with self.lock:
            if self.refreshing:
                return
            self.refreshing = True
            self.snapshot_cache = None
        changed = False
        cfg = dict(DEFAULT_CONFIG)
        drive_sync = None
        drive_error = ""
        roster_error = ""
        root = BASE / "dados" / "matrizes"
        new_status = []
        any_ok = False
        errors = False
        try:
            cfg = load_config()
            root = resolve(cfg["matrices_dir"])
            try:
                drive_sync = sync_drive_matrices(force=force)
            except Exception as exc:
                drive_error = f"Google Drive: sincronização indisponível ({type(exc).__name__})."
                logger.warning("Sincronização Google Drive indisponível (%s).", type(exc).__name__)
            if not root.is_dir():
                raise FileNotFoundError(f"Pasta de matrizes indisponível: {root}")
            paths = list_matrix_files(root)
            present = {str(p.resolve()) for p in paths}
            with self.lock:
                for removed in set(self.matrix_cache) - present:
                    del self.matrix_cache[removed]
                    changed = True
                    logger.info("Uma matriz ausente foi retirada da memória operacional.")
            for matrix_index, p in enumerate(paths, start=1):
                logger.info("Leitura de matriz iniciada (%s de %s).", matrix_index, len(paths))
                key = str(p.resolve())
                prev = self.matrix_cache.get(key)
                try:
                    st = p.stat()
                    quick = (st.st_size, st.st_mtime_ns)
                    if prev and prev["fingerprint"] == quick and not force:
                        new_status.append({"name":p.name,"operator":", ".join(sorted({str(r.get("operator", "")).strip() for r in prev.get("records", []) if str(r.get("operator", "")).strip()})),"state":"Sem alteração","rows":prev["rows"],"error":"","warnings":prev["warnings"]})
                        any_ok = True
                        continue
                    fp = stable_fingerprint(p, settle_seconds=.2, retries=2)
                    if prev and prev["fingerprint"] == fp and not force:
                        new_status.append({"name":p.name,"operator":", ".join(sorted({str(r.get("operator", "")).strip() for r in prev.get("records", []) if str(r.get("operator", "")).strip()})),"state":"Estável — sem alteração","rows":prev["rows"],"error":"","warnings":prev["warnings"]})
                        any_ok = True
                        continue
                    parsed = read_matrix(p)
                    self.matrix_cache[key] = {"fingerprint":fp,"records":parsed["records"],"rows":parsed["rows"],"warnings":parsed["warnings"]}
                    changed = True
                    operator_names = sorted({str(r.get("operator", "")).strip() for r in parsed["records"] if str(r.get("operator", "")).strip()})
                    new_status.append({"name":p.name,"operator":", ".join(operator_names),"state":"Atualizado","rows":parsed["rows"],"error":"","warnings":parsed["warnings"]})
                    logger.info("Matriz lida; linhas=%s; avisos=%s.", parsed["rows"], len(parsed["warnings"]))
                    any_ok=True
                except Exception as exc:
                    errors=True
                    msg="Falha de leitura; confira a integridade e os cabeçalhos da matriz."
                    previous_records = prev.get("records", []) if prev else []
                    operator_names = sorted({str(r.get("operator", "")).strip() for r in previous_records if str(r.get("operator", "")).strip()})
                    new_status.append({"name":p.name,"operator":", ".join(operator_names),"state":"Falha — dados anteriores preservados" if prev else "Falha de leitura","rows":prev["rows"] if prev else 0,"error":msg,"warnings":prev["warnings"] if prev else []})
                    logger.warning("Leitura de matriz falhou (%s); dados anteriores preservados quando disponíveis.", type(exc).__name__)
            # The responsible roster is checked every cycle; a failed read never replaces a valid roster.
            roster_path=resolve(cfg["responsibles_file"])
            try:
                fp=stable_fingerprint(roster_path,settle_seconds=.15,retries=2)
                if fp!=self.roster_fp or self.roster.empty:
                    roster,_=read_responsibles(roster_path)
                    self.roster=roster
                    self.roster_fp=fp
                    changed = True
                    logger.info("Cadastro de responsáveis carregado; registros=%s.",len(roster))
            except Exception as exc:
                roster_error="Cadastro de responsáveis indisponível; verifique caminho, formato e cabeçalhos."
                new_status.append({"name":roster_path.name,"operator":"","state":"Falha no cadastro; responsáveis anteriores preservados","rows":0,"error":roster_error,"warnings":[]})
                logger.warning("Cadastro de responsáveis preservado após falha (%s).", type(exc).__name__)
            self.file_status=new_status
            if not paths:
                self.last_message="Nenhuma matriz .xlsm encontrada; confira a pasta configurada."
                self.last_error=" | ".join(x for x in (drive_error,roster_error) if x)
            elif any_ok and not errors:
                self.last_success=datetime.now().astimezone()
                self.last_message=f"Leitura concluída: {len(paths)} matriz(es), {sum(x['rows'] for x in new_status)} linhas."
                if drive_sync and drive_sync.get("synced"):
                    self.last_message += f" Google Drive sincronizado: {drive_sync['count']} matrizes; {drive_sync['downloaded']} arquivo(s) novo(s) ou alterado(s)."
                elif drive_sync and drive_sync.get("enabled") and not drive_sync.get("synced"):
                    self.last_message += " Próxima verificação do Google Drive no intervalo configurado."
                self.last_error=" | ".join(x for x in (drive_error,roster_error) if x)
            elif any_ok:
                self.last_message="Leitura parcial; os últimos dados válidos foram mantidos nos arquivos com falha."
                self.last_error=" | ".join(x for x in (drive_error,roster_error) if x)
            else:
                self.last_message="Nenhum arquivo pôde ser lido; os dados anteriores permanecem disponíveis."
                self.last_error=" | ".join(x for x in (drive_error,roster_error) if x)
            if self.last_error:
                self.last_message += " " + self.last_error
            if changed or self.last_date_rebuild != date.today():
                self.rebuild(cfg)
            else:
                with self.lock:
                    self.snapshot_cache = None
        except Exception as exc:
            self.last_error="Atualização indisponível; confira o diretório de matrizes e as permissões do serviço."
            self.last_message="Atualização indisponível; os últimos dados carregados foram preservados."
            self.file_status=[{"name":"Fontes configuradas","operator":"","state":"Falha de leitura","rows":0,"error":self.last_error,"warnings":[]}]
            logger.error("Atualização geral indisponível (%s).", type(exc).__name__)
        finally:
            with self.lock:
                self.refreshing=False
                self.snapshot_cache = None

    def rebuild(self,cfg=None):
        cfg=cfg or load_config()
        parts=[pd.DataFrame(v["records"]) for v in self.matrix_cache.values() if v.get("records")]
        records=pd.concat(parts,ignore_index=True) if parts else empty_records()
        if not records.empty:
            records,self.duplicate_count=de_duplicate(records)
            records=add_responsible(records,self.roster,read_aliases(ALIASES))
            records["supervision_key"] = records.apply(supervision_key, axis=1)
            supervision_rows=read_manual_csv(SUPERVISIONS,["supervision_key","supervisor"])
            supervision_map=dict(zip(supervision_rows.supervision_key.astype(str),supervision_rows.supervisor.astype(str))) if not supervision_rows.empty else {}
            source_supervisors=records.get("source_supervisor",pd.Series("",index=records.index)).fillna("").astype(str)
            records["supervisor"]=[supervision_map.get(str(key),source) for key,source in zip(records.supervision_key,source_supervisors)]
            overrides=read_manual_csv(MARKERS,["record_id","marcado"])
            if not overrides.empty:
                ov=dict(zip(overrides.record_id,overrides.marcado))
                records["marker_status"]=[ov.get(x,m) for x,m in zip(records.record_id,records.marker_status)]
            records["marker_status"]=records.marker_status.fillna("Revisar")
            records["pending_class"]=[
                calculate_pending(mark, contact, date.today(), cfg["pending_days"], cfg.get("pending_red_days",10))
                if is_active(status) and not is_completed(status) else ""
                for status, mark, contact in zip(records.status, records.marker_status, records.last_contact)
            ]
        else:
            self.duplicate_count=0
        # Recalculate date-dependent classifications without reparsing workbooks.
        now=date.today()
        if not records.empty:
            records["pending_class"]=[
                calculate_pending(mark, contact, now, cfg["pending_days"], cfg.get("pending_red_days",10))
                if is_active(status) and not is_completed(status) else ""
                for status, mark, contact in zip(records.status, records.marker_status, records.last_contact)
            ]
        with self.lock:
            self.records=records
            self.last_date_rebuild=now
            self.snapshot_cache = None

    def mark(self, record_id, marked):
        if marked not in {"Sim","Não"}:
            raise ValueError("Marcação precisa ser Sim ou Não.")
        if self.records.empty or record_id not in set(self.records.record_id):
            raise KeyError("Registro não encontrado na carga atual.")
        rows=read_manual_csv(MARKERS,["record_id","marcado"])
        rows=rows[rows.record_id.astype(str)!=str(record_id)]
        rows=pd.concat([rows,pd.DataFrame([{"record_id":record_id,"marcado":marked}])],ignore_index=True)
        rows.to_csv(MARKERS,index=False,encoding="utf-8-sig")
        self.rebuild()

    def save_supervision(self, key, supervisor):
        key=str(key or "").strip()[:512]
        supervisor=str(supervisor or "").strip()
        if not key:
            raise ValueError("Registro de supervisão inválido.")
        if supervisor and supervisor not in SUPERVISION_OPTIONS:
            raise ValueError("Opção de supervisão inválida.")
        rows=read_manual_csv(SUPERVISIONS,["supervision_key","supervisor"])
        rows=rows[rows.supervision_key.astype(str)!=key]
        if supervisor:
            rows=pd.concat([rows,pd.DataFrame([{"supervision_key":key,"supervisor":supervisor}])],ignore_index=True)
        SUPERVISIONS.parent.mkdir(parents=True,exist_ok=True)
        tmp=SUPERVISIONS.with_name(SUPERVISIONS.name+".tmp")
        rows.to_csv(tmp,index=False,encoding="utf-8-sig")
        os.replace(tmp,SUPERVISIONS)
        self.rebuild()


    def snapshot(self, query, user_scope=None):
        cacheable = user_scope is None and not any((values or [""])[0] for values in query.values())
        with self.lock:
            if cacheable and not self.refreshing and self.snapshot_cache is not None:
                return self.snapshot_cache
            records=self.records.copy()
            file_status=list(self.file_status)
            last_success=self.last_success
            message=self.last_message
            refreshing=self.refreshing
            duplicate_count=self.duplicate_count
            last_error=self.last_error
            responsibles_loaded=not self.roster.empty
        cfg=load_config()
        if user_scope is not None:
            scope_key = norm_key(user_scope)
            if scope_key and not records.empty:
                records = records[records.responsible.map(norm_key) == scope_key].copy()
            else:
                records = records.iloc[0:0].copy()
            # Diagnostics can mention matrices and operators outside this account's scope.
            file_status = []
        all_records=records.copy()
        records=filter_records(records,query)
        now=date.today()
        active=records[records.status.map(is_active)] if not records.empty else records
        completed=active[active.status.map(is_completed)] if not active.empty else active
        pending=pending_records(records,cfg["pending_days"],now,cfg.get("pending_red_days",10)) if not records.empty else records
        services=[]
        for service in SERVICES:
            g=records[records.service==service] if not records.empty else records
            a=g[g.status.map(is_active)] if not g.empty else g
            c=a[a.status.map(is_completed)] if not a.empty else a
            p=pending[pending.service==service] if not pending.empty else pending
            inactive=g[g.status.map(is_inactive)] if not g.empty else g
            services.append({"key":service,"name":service,"active":len(a),"inactive":len(inactive),"completed":len(c),"inProgress":len(a)-len(c),"pending":len(p),"achieved":len(c)})
        indicators=classify_indicator_records(records)
        indicator_counts={k:{"count":len(v),"clients":int(v.client.nunique()) if not v.empty else 0} for k,v in indicators.items()}
        quality=make_quality(records,file_status,now,cfg["stale_contact_days"])
        # The workbook's traffic-light icons are conditional formatting on each
        # service's last-contact date; do not turn every record into a manual-review alert.
        qrecords=[]
        if not quality.empty:
            group_cols=["tipo"]
            for typ,g in quality.groupby("tipo",dropna=False):
                note=str(g.iloc[0].get("detalhe") or "Verifique os registros detalhados.")
                qrecords.append({"type":str(typ),"count":len(g),"note":note})
        owner_groups=[]
        if not records.empty:
            for owner,g in records.groupby("responsible",dropna=False):
                a=g[g.status.map(is_active)]; c=a[a.status.map(is_completed)]; p=pending[pending.responsible==owner] if not pending.empty else pending
                in_progress=a[~a.status.map(is_completed)]
                pending_in_progress=p[~p.status.map(is_completed)] if not p.empty else p
                owner_groups.append({"name":str(owner),"processes":len(g),"active":len(a),"completed":len(c),"inProgress":len(in_progress),"pending":len(p),"pendingInProgress":len(pending_in_progress),"completionRate":round(len(c)/len(a)*100,1) if len(a) else 0,"pendingRate":round(len(pending_in_progress)/len(in_progress)*100,1) if len(in_progress) else 0,"clients":int(g.client.nunique())})
            owner_groups.sort(key=lambda x:(x["name"]=="Responsável não identificado",x["name"].casefold()))
        priorities=[]
        cred=records[records.service=="CREDENCIAMENTO"] if not records.empty else records
        if not cred.empty:
            for priority,g in cred.groupby("priority",dropna=False): priorities.append({"name":str(priority or "Sem prioridade"),"processes":len(g)})
            priorities.sort(key=lambda x:-x["processes"])
        mapped=[]
        for _,r in records.iterrows():
            age=(now-r.last_contact).days if r.get("last_contact") is not None and not pd.isna(r.get("last_contact")) else None
            mapped.append({"recordId":str(r.get("record_id","")),"code":str(r.get("client_code") or r.get("insurance_id") or ""),"client":str(r.get("client") or ""),"operator":str(r.get("operator") or ""),"service":str(r.get("service") or ""),"category":str(r.get("category") or ""),"priority":str(r.get("priority") or ""),"status":str(r.get("status") or ""),"owner":str(r.get("responsible") or "Responsável não identificado"),"supervisor":str(r.get("supervisor") or ""),"supervisionKey":str(r.get("supervision_key") or ""),"lastContact":iso(r.get("last_contact")),"days":age,"marker":str(r.get("marker_status") or "Revisar"),"pendingClass":str(r.get("pending_class") or ""),"source":str(r.get("source") or ""),"sourceRow":int(r.get("source_row") or 0),"notes":str(r.get("notes") or r.get("detail") or ""),"clientMatch":str(r.get("client_match") or "")})
        pending_ids={str(x) for x in pending.record_id} if not pending.empty else set()
        pending_mapped=[p for p in mapped if p["recordId"] in pending_ids]
        all_opts={"owners":sorted({str(x) for x in all_records.get("responsible",[]) if str(x).strip()}),"priorities":sorted({str(x) for x in all_records.get("priority",[]) if str(x).strip()}),"categories":sorted({str(x) for x in all_records.get("category",[]) if str(x).strip()}),"services":list(SERVICES),"clients":sorted({str(x).strip() for x in all_records.get("client",[]) if str(x).strip()} | ({"Cliente não informado"} if all_records.get("client",pd.Series(dtype=object)).isna().any() or any(not str(x).strip() for x in all_records.get("client",[])) else set())),"operators":sorted({str(x) for x in all_records.get("operator",[]) if str(x).strip()}),"statuses":sorted({str(x) for x in all_records.get("status",[]) if str(x).strip()}),"supervisors":sorted(set(SUPERVISION_OPTIONS)|{"Sem supervisão"}|{str(x).strip() for x in all_records.get("supervisor",[]) if str(x).strip()})}
        quality_rows=[]
        if not quality.empty:
            for _,r in quality.iterrows():
                quality_rows.append({"type":str(r.get("tipo") or "Alerta"),"client":str(r.get("cliente") or ""),"operator":str(r.get("operadora") or ""),"service":str(r.get("serviço") or ""),"status":str(r.get("status") or ""),"lastContact":iso(r.get("último_contato")),"source":str(r.get("fonte") or ""),"detail":str(r.get("detalhe") or "")})
        updated=last_success.isoformat(timespec="seconds") if last_success else None
        response={"mode":"live","statusLabel":"ATUALIZAÇÃO EM ANDAMENTO" if refreshing else ("MATRIZES · COM AVISOS" if last_error or any(f.get("error") or f.get("warnings") for f in file_status) else "MATRIZES · ATUALIZADAS"),"statusMessage":message,"updatedAt":updated,"responsiblesLoaded":responsibles_loaded,"referenceDate":now.isoformat(),"kpis":{"active":len(active),"inactive":int(records.status.map(is_inactive).sum()) if not records.empty else 0,"completed":len(completed),"inProgress":len(active)-len(completed),"pending":len(pending),"owners":len({x["name"] for x in owner_groups if x["name"]!="Responsável não identificado"}),"unassigned":int((records.responsible=="Responsável não identificado").sum()) if not records.empty else 0,"completionRate":round(len(completed)/len(active)*100) if len(active) else 0,"markerReview":sum(x["marker"]=="Revisar" and is_active(x["status"]) and not is_completed(x["status"]) for x in mapped)},"services":services,"processes":mapped,"pendingRecords":pending_mapped,"owners":owner_groups,"priorities":priorities,"indicators":indicator_counts,"quality":quality_rows,"qualitySummary":qrecords,"fileStatus":file_status,"filterOptions":all_opts,"config":{"pendingDays":cfg["pending_days"],"pendingRedDays":cfg.get("pending_red_days",10),"refreshSeconds":cfg["refresh_seconds"],"staleContactDays":cfg["stale_contact_days"]},"duplicates":duplicate_count}
        if cacheable:
            with self.lock:
                if not self.refreshing:
                    self.snapshot_cache=response
        return response

def filter_records(df,query):
    if df.empty:return df
    out=df
    filter_fields=[
        ("client","client","Cliente não informado"),("owner","responsible","Responsável não identificado"),
        ("status","status","Sem status"),("supervisor","supervisor","Sem supervisão"),
        ("priority","priority","Sem prioridade"),("category","category","Sem categoria"),
        ("service","service","")
    ]
    for qkey,col,fallback in filter_fields:
        values=[str(v) for v in (query.get(qkey) or []) if str(v).strip()]
        if values:
            series=out[col].fillna("").astype(str)
            if fallback:
                series=series.mask(series.str.strip()=="",fallback)
            out=out[series.isin(values)]
    timeline_mode=(query.get("timeline_mode") or ["day"])[0]
    timeline_values=[str(v) for v in (query.get("timeline_value") or []) if str(v).strip()]
    if timeline_values:
        def matches_timeline(value):
            if value is None or pd.isna(value): return False
            stamp=pd.Timestamp(value).date().isoformat()
            if timeline_mode=="month": key=stamp[:7]
            elif timeline_mode=="quarter":
                year,month=stamp[:4],int(stamp[5:7])
                key=f"{year}-Q{(month+2)//3}"
            elif timeline_mode=="year": key=stamp[:4]
            else: key=stamp
            return key in timeline_values
        out=out[out.last_contact.map(matches_timeline)]
    operator=(query.get("operator") or [""])[0].strip().casefold()
    search=(query.get("search") or [""])[0].strip().casefold()
    for term,cols in [(operator,["operator"]),(search,["client","operator","service","category","priority","status","responsible","supervisor","client_code","source"])]:
        if term:
            mask=False
            for col in cols:mask=mask|out[col].fillna("").astype(str).str.casefold().str.contains(term,regex=False)
            out=out[mask]
    start=(query.get("date_from") or [""])[0]; end=(query.get("date_to") or [""])[0]
    if start:out=out[out.last_contact.map(lambda x:x is not None and pd.notna(x) and x.isoformat()>=start)]
    if end:out=out[out.last_contact.map(lambda x:x is not None and pd.notna(x) and x.isoformat()<=end)]
    period=(query.get("period") or ["all"])[0]
    if period in {"7","30","90"}:
        cutoff=date.today()-timedelta(days=int(period))
        out=out[out.last_contact.map(lambda x:x is not None and pd.notna(x) and x>=cutoff)]
    return out

STORE=DashboardStore()

class Handler(BaseHTTPRequestHandler):
    server_version = "DuarteDashboard"
    sys_version = ""
    def __init__(self,*args,**kwargs):super().__init__(*args,**kwargs)
    def log_message(self,fmt,*args):
        # Request paths and query strings can contain client names; do not log them.
        return
    def _secure_cookie(self):
        forwarded = self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().casefold()
        railway = bool(os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_PUBLIC_DOMAIN"))
        return forwarded == "https" or railway
    def _cookie_token(self):
        jar=SimpleCookie()
        try: jar.load(self.headers.get("Cookie", ""))
        except Exception: return ""
        return jar.get(_SESSION_COOKIE).value if jar.get(_SESSION_COOKIE) else ""
    def has_session(self):
        token=self._cookie_token()
        if not token:return False
        now=time.time()
        with _sessions_lock:
            session=_sessions.get(token)
            if not session:return False
            if session["expires"]<=now:
                _sessions.pop(token,None)
                return False
            username = str(session.get("username", ""))
            if username and username != os.environ.get("DASHBOARD_USER", ""):
                try:
                    with _accounts_lock:
                        account = self._accounts().get(username)
                except RuntimeError:
                    account = None
                if not account or account.get("disabled", False):
                    _sessions.pop(token, None)
                    return False
            return True
    def _session_username(self):
        token = self._cookie_token()
        with _sessions_lock:
            session = _sessions.get(token)
            if not session or session.get("expires", 0) <= time.time():
                return ""
            return str(session.get("username", ""))
    def _is_admin(self, username=None):
        username = username or self._session_username()
        if not username:
            return False
        if hmac.compare_digest(username, os.environ.get("DASHBOARD_USER", "\\0")):
            return True
        try:
            with _accounts_lock:
                account = self._accounts().get(username, {})
        except RuntimeError:
            return False
        return account.get("role") == "Admin" and not account.get("disabled", False)
    def _session_account(self, username=None):
        username = username or self._session_username()
        if not username or username == os.environ.get("DASHBOARD_USER", ""):
            return {}
        try:
            with _accounts_lock:
                return dict(self._accounts().get(username, {}))
        except RuntimeError:
            return {}
    def _needs_password_change(self, username=None):
        return bool(self._session_account(username).get("must_change_password", False))
    def _can_access_record(self, record_id):
        if self._is_admin():
            return True
        scope = norm_key(self._session_account().get("operator_name", ""))
        if not scope:
            return False
        with STORE.lock:
            matches = STORE.records[STORE.records.record_id.astype(str) == str(record_id)] if not STORE.records.empty else STORE.records
            return not matches.empty and bool(matches.responsible.map(norm_key).eq(scope).all())
    def _can_access_supervision_key(self, key):
        if self._is_admin():
            return True
        scope = norm_key(self._session_account().get("operator_name", ""))
        if not scope:
            return False
        with STORE.lock:
            matches = STORE.records[STORE.records.supervision_key.astype(str) == str(key)] if not STORE.records.empty else STORE.records
            return not matches.empty and bool(matches.responsible.map(norm_key).eq(scope).all())
    def require_admin(self):
        if not self.authorize():
            return False
        if not self._is_admin():
            self.send_json({"error": "Acesso restrito a administradores."}, 403)
            return False
        return True
    def _auth_configured(self):
        return bool(os.environ.get("DASHBOARD_USER", "") and os.environ.get("DASHBOARD_PASSWORD", ""))
    def _accounts(self):
        try:
            data = json.loads(_ACCOUNTS_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError) as exc:
            logger.error("Cadastro de contas indisponível; nenhuma conta nova será criada.")
            raise RuntimeError("Cadastro de contas indisponível. Peça ao administrador para verificar o armazenamento persistente.") from exc
    def _password_matches(self, stored, password):
        return _password_record_matches(stored, password)
    def _valid_login(self, username, password):
        admin_user = os.environ.get("DASHBOARD_USER", "")
        admin_password = os.environ.get("DASHBOARD_PASSWORD", "")
        admin_match = bool(admin_user and admin_password and hmac.compare_digest(username, admin_user) and hmac.compare_digest(password, admin_password))
        if admin_match:
            return True
        with _accounts_lock:
            account = self._accounts().get(username)
        if account and account.get("disabled", False):
            return False
        return bool(account and self._password_matches(account, password))
    def _rate_limited(self, ip, now):
        with _login_attempts_lock:
            attempts = [stamp for stamp in _login_attempts.get(ip, []) if now - stamp < 900]
            _login_attempts[ip] = attempts
            return len(attempts) >= 10
    def _failed_attempt(self, ip, now):
        with _login_attempts_lock:
            _login_attempts.setdefault(ip, []).append(now)
    def send_json(self,obj,status=200,headers=None):
        data=json.dumps(obj,ensure_ascii=False,default=str).encode("utf-8")
        compressed="gzip" in self.headers.get("Accept-Encoding","").lower()
        if compressed:data=gzip.compress(data,compresslevel=5)
        self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store, max-age=0");self.send_header("Pragma","no-cache");self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","strict-origin-when-cross-origin")
        if compressed:self.send_header("Content-Encoding","gzip");self.send_header("Vary","Accept-Encoding")
        if headers:
            for key,value in headers.items():self.send_header(key,value)
        self.end_headers();self.wfile.write(data)
    def send_file(self,relative):
        path=(BASE/relative).resolve()
        if not path.is_file() or BASE not in path.parents:return self.send_json({"error":"Recurso não encontrado."},404)
        payload=path.read_bytes()
        if relative == "painelgeral.html" and not self._is_admin():
            html = payload.decode("utf-8")
            html = re.sub(r'\s*<div class="nav-caption admin-nav-caption"[^>]*>.*?</a>\s*<a class="nav-item admin-nav-item"[^>]*>.*?</a>', "", html, flags=re.S)
            html = re.sub(r'<div class="view-panel admin-view"[^>]*>.*?</div>', "", html, flags=re.S)
            payload = html.encode("utf-8")
        mime=mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200);self.send_header("Content-Type",mime+("; charset=utf-8" if mime.startswith("text/") or "javascript" in mime else ""));self.send_header("Content-Length",str(len(payload)));self.send_header("Cache-Control","private, no-cache, must-revalidate" if relative.startswith("assets/") else "no-store, max-age=0");self.send_header("Pragma","no-cache");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","strict-origin-when-cross-origin");self.send_header("X-Frame-Options","DENY");self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload)
    def authorize(self):
        if not self._auth_configured():
            self.send_json({"error":"Acesso indisponível: o administrador precisa configurar as credenciais do painel."},503)
            return False
        if self.has_session():return True
        self.send_json({"error":"Sessão encerrada. Entre novamente."},401)
        return False
    def _redirect(self, location, status=303):
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
    def do_GET(self):
        parsed=urlparse(self.path)
        if parsed.path=="/api/health":return self.send_json({"ok":True,"refreshing":STORE.refreshing,"updatedAt":STORE.last_success.isoformat(timespec="seconds") if STORE.last_success else None})
        if parsed.path=="/":
            destination="/login.html"
            if self.has_session() and self._auth_configured():
                destination="/primeiro-acesso.html" if self._needs_password_change() else "/painelgeral.html"
            return self._redirect(destination)
        if parsed.path=="/login":return self._redirect("/login.html",301)
        if parsed.path=="/reset-senha.html":return self.send_file("reset-senha.html")
        if parsed.path=="/primeiro-acesso.html":return self.send_file("primeiro-acesso.html")
        if parsed.path=="/login.html":
            if self.has_session() and self._auth_configured():
                return self._redirect("/primeiro-acesso.html" if self._needs_password_change() else "/painelgeral.html")
            return self.send_file("login.html")
        if parsed.path in {"/assets/login.css","/assets/login.js","/assets/brand-logo.png","/assets/reset-password.js","/assets/first-access.js"}:
            return self.send_file(parsed.path.lstrip("/"))
        module_aliases={"/resumo.html":"resumo","/credenciamento.html":"credenciamento","/reajuste.html":"reajuste","/extensao.html":"extensao","/aproximacao.html":"aproximacao","/produtividade.html":"produtividade","/pendentes.html":"pendentes","/alertas.html":"alertas","/processos.html":"processos"}
        if parsed.path in {"/painelgeral.html", *module_aliases}:
            if not self.has_session():return self._redirect("/login.html")
            if self._needs_password_change():return self._redirect("/primeiro-acesso.html")
            if not self._auth_configured():return self.send_json({"error":"Acesso indisponível: o administrador precisa configurar as credenciais do painel."},503)
            if parsed.path in module_aliases:return self._redirect(f"/painelgeral.html#{module_aliases[parsed.path]}")
            return self.send_file("painelgeral.html")
        if not self.authorize():return
        if parsed.path=="/api/session":
            username = self._session_username()
            account = self._session_account(username)
            return self.send_json({"authenticated":True,"username":username,"role":"Admin" if self._is_admin(username) else "Visualizador","operatorName":str(account.get("operator_name", "")),"mustChangePassword":bool(account.get("must_change_password", False))})
        if parsed.path=="/api/admin/users":
            if not self.require_admin(): return
            return self.send_json(admin_users_payload(self))
        if parsed.path=="/api/admin/logs":
            if not self.require_admin(): return
            return self.send_json(admin_logs_payload())
        if parsed.path=="/api/admin/dashboard":
            if not self.require_admin(): return
            return self.send_json(STORE.snapshot(parse_qs(parsed.query)))
        if parsed.path=="/api/dashboard":
            username = self._session_username()
            scope = None if self._is_admin(username) else str(self._session_account(username).get("operator_name", ""))
            return self.send_json(STORE.snapshot(parse_qs(parsed.query), user_scope=scope))
        allowed={"assets/styles.css","assets/app.css","assets/data-service.js","assets/dashboard-metrics.js","assets/charts.js","assets/app.js","assets/admin.js","assets/reset-password.js"}
        relative=parsed.path.lstrip("/")
        if relative not in allowed:return self.send_json({"error":"Recurso não encontrado."},404)
        return self.send_file(relative)
    def login(self):
        if not self._auth_configured():
            return self.send_json({"error":"Configure DASHBOARD_USER e DASHBOARD_PASSWORD como variáveis privadas do serviço."},503)
        ip=self.client_address[0]
        now=time.time()
        if self._rate_limited(ip, now):
            return self.send_json({"error":"Muitas tentativas. Aguarde 15 minutos e tente novamente."},429)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n<=0 or n>4000:return self.send_json({"error":"Dados de acesso inválidos."},400)
            body=json.loads(self.rfile.read(n))
            username=str(body.get("username",""))[:256]
            password=str(body.get("password",""))[:1024]
        except Exception:
            return self.send_json({"error":"Dados de acesso inválidos."},400)
        try:
            ok = self._valid_login(username, password)
        except RuntimeError as exc:
            return self.send_json({"error":str(exc)},503)
        if not ok:
            self._failed_attempt(ip, now)
            _login_event(username, False, "credenciais inválidas ou conta bloqueada", ip)
            return self.send_json({"error":"Usuário ou senha incorretos."},401)
        _login_event(username, True, "", ip)
        with _login_attempts_lock:_login_attempts.pop(ip,None)
        if username != os.environ.get("DASHBOARD_USER", "") and self._session_account(username).get("must_change_password", False):
            return self.send_json({"ok":True,"mustChangePassword":True,"redirect":"/primeiro-acesso.html"})
        token=secrets.token_urlsafe(32)
        with _sessions_lock:_sessions[token]={"expires":now+_SESSION_TTL,"username":username}
        secure="; Secure" if self._secure_cookie() else ""
        cookie=f"{_SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={_SESSION_TTL}{secure}"
        return self.send_json({"ok":True,"redirect":"/painelgeral.html"},200,{"Set-Cookie":cookie})
    def register(self):
        if not self._auth_configured():
            return self.send_json({"error":"O administrador precisa configurar as credenciais do painel antes do cadastro."},503)
        invite = os.environ.get("DASHBOARD_INVITE_CODE", "")
        if not invite:
            return self.send_json({"error":"Cadastro fechado. Peça ao administrador um código de convite e a liberação do cadastro."},403)
        ip = self.client_address[0]
        now = time.time()
        if self._rate_limited(ip, now):
            return self.send_json({"error":"Muitas tentativas. Aguarde 15 minutos e tente novamente."},429)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n <= 0 or n > 4000:
                return self.send_json({"error":"Dados de cadastro inválidos."},400)
            body = json.loads(self.rfile.read(n))
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            supplied_invite = str(body.get("inviteCode", ""))
        except Exception:
            return self.send_json({"error":"Dados de cadastro inválidos."},400)
        if not hmac.compare_digest(supplied_invite, invite):
            self._failed_attempt(ip, now)
            return self.send_json({"error":"Código de convite inválido."},403)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,31}", username):
            return self.send_json({"error":"O usuário deve ter 3 a 32 caracteres: letras, números, ponto, hífen ou sublinhado."},400)
        if len(password) < 12 or len(password) > 1024:
            return self.send_json({"error":"A senha precisa ter pelo menos 12 caracteres."},400)
        if hmac.compare_digest(username.casefold(), os.environ.get("DASHBOARD_USER", "").casefold()):
            return self.send_json({"error":"Esse usuário está reservado ao administrador."},409)
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS)
        account = {"salt":salt.hex(),"hash":digest.hex(),"iterations":_PASSWORD_ITERATIONS,"role":"Visualizador","disabled":False,"created_at":datetime.now().astimezone().isoformat(timespec="seconds")}
        try:
            with _accounts_lock:
                accounts = self._accounts()
                if username in accounts or any(k.casefold() == username.casefold() for k in accounts):
                    return self.send_json({"error":"Não foi possível criar a conta com esses dados. Verifique o usuário ou fale com o administrador."},409)
                accounts[username] = account
                _ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
                tmp = _ACCOUNTS_FILE.with_name(_ACCOUNTS_FILE.name + ".tmp")
                tmp.write_text(json.dumps(accounts, ensure_ascii=False), encoding="utf-8")
                try: os.chmod(tmp, 0o600)
                except OSError: pass
                os.replace(tmp, _ACCOUNTS_FILE)
        except RuntimeError as exc:
            return self.send_json({"error":str(exc)},503)
        token = secrets.token_urlsafe(32)
        with _sessions_lock:_sessions[token]={"expires":now+_SESSION_TTL,"username":username}
        _login_event(username, True, "cadastro com convite", ip)
        secure="; Secure" if self._secure_cookie() else ""
        cookie=f"{_SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={_SESSION_TTL}{secure}"
        with _login_attempts_lock:_login_attempts.pop(ip,None)
        return self.send_json({"ok":True,"redirect":"/painelgeral.html"},201,{"Set-Cookie":cookie})
    def do_POST(self):
        parsed=urlparse(self.path)
        if parsed.path=="/api/login":return self.login()
        if parsed.path=="/api/register":return self.register()
        if parsed.path=="/api/password/first-access":
            if not self._auth_configured():
                return self.send_json({"error":"Acesso indisponível: o administrador precisa configurar as credenciais do painel."}, 503)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n <= 0 or n > 5000: return self.send_json({"error":"Dados inválidos."}, 400)
                body = json.loads(self.rfile.read(n))
                result, cookie = complete_first_access(body, self.client_address[0], self._secure_cookie())
                return self.send_json(result, 200, {"Set-Cookie": cookie})
            except ValueError as exc:
                return self.send_json({"error":str(exc)}, 400)
            except RuntimeError as exc:
                return self.send_json({"error":str(exc)}, 503)
            except Exception:
                return self.send_json({"error":"Não foi possível concluir o primeiro acesso."}, 400)
        if parsed.path=="/api/password/reset":
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n <= 0 or n > 5000: return self.send_json({"error":"Dados inválidos."}, 400)
                body = json.loads(self.rfile.read(n))
                return self.send_json(complete_password_reset(body))
            except ValueError as exc:
                return self.send_json({"error":str(exc)}, 400)
            except Exception:
                return self.send_json({"error":"Não foi possível concluir a redefinição."}, 400)
        if parsed.path=="/api/logout":
            token=self._cookie_token()
            with _sessions_lock:_sessions.pop(token,None)
            secure="; Secure" if self._secure_cookie() else ""
            return self.send_json({"ok":True},200,{"Set-Cookie":f"{_SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0{secure}"})
        if not self.authorize():return
        try:
            n=int(self.headers.get("Content-Length","0"))
            limit = 8_000_000 if parsed.path in {"/api/responsibles", "/api/admin/export.csv"} else 20000
            if n<0 or n>limit:return self.send_json({"error":"Requisição muito grande."},413)
            body=json.loads(self.rfile.read(n) or b"{}")
            if (parsed.path.startswith("/api/admin/") or parsed.path=="/api/responsibles") and not self.require_admin(): return
            if parsed.path=="/api/admin/export.csv":
                content, filename = _admin_export_csv(body)
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Cache-Control", "no-store, max-age=0")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(content)
                return
            if parsed.path=="/api/admin/provision-operators":
                return self.send_json(admin_provision_operators(body, self._session_username()), 201)
            if parsed.path=="/api/admin/users":
                return self.send_json(admin_create_user(body, self._session_username()), 201)
            if parsed.path=="/api/admin/user-action":
                return self.send_json(admin_user_action(body, self._session_username()))
            if parsed.path=="/api/admin/reset-password":
                return self.send_json(admin_start_reset(body, self._session_username()))
            if parsed.path=="/api/responsibles":
                return self.send_json(install_responsibles_upload(body, self._session_username()))
            if parsed.path=="/api/refresh":
                threading.Thread(target=STORE.refresh,kwargs={"force":True},daemon=True).start()
                return self.send_json({"ok":True,"message":"Atualização iniciada."},202)
            if parsed.path=="/api/marker":
                record_id = str(body.get("record_id", ""))
                if not self._can_access_record(record_id):
                    return self.send_json({"error":"Registro não disponível para esta conta."}, 404)
                STORE.mark(record_id,str(body.get("marked","")))
                return self.send_json({"ok":True})
            if parsed.path=="/api/supervision":
                supervision_key_value = str(body.get("supervision_key", ""))
                if not self._can_access_supervision_key(supervision_key_value):
                    return self.send_json({"error":"Registro não disponível para esta conta."}, 404)
                STORE.save_supervision(supervision_key_value,str(body.get("supervisor","")))
                return self.send_json({"ok":True})
            return self.send_json({"error":"Endpoint não encontrado."},404)
        except ValueError as exc:
            return self.send_json({"error":str(exc)},400)
        except KeyError:
            return self.send_json({"error":"O registro solicitado não está disponível na carga atual."},404)
        except Exception as exc:
            logger.warning("Requisição da API rejeitada (%s).", type(exc).__name__)
            return self.send_json({"error":"Não foi possível processar a solicitação. Revise os dados e tente novamente."},400)

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True

def refresh_loop():
    while True:
        time.sleep(load_config()["refresh_seconds"])
        if not STORE.refreshing:STORE.refresh()

def main():
    cfg=load_config()
    port=int(os.environ.get("PORT",cfg["port"]))
    host="0.0.0.0" if os.environ.get("PORT") or cfg.get("listen_on_lan",False) else "127.0.0.1"
    server=Server((host,port),Handler)
    url=f"http://127.0.0.1:{port}"
    threading.Thread(target=STORE.refresh,daemon=True).start()
    threading.Thread(target=refresh_loop,daemon=True).start()
    print(f"Painel Duarte iniciado em {host}:{port}")
    if not (os.environ.get("DASHBOARD_USER") and os.environ.get("DASHBOARD_PASSWORD")):
        print("ATENÇÃO: configure DASHBOARD_USER e DASHBOARD_PASSWORD para liberar o acesso pela tela de login.")
    print("A leitura inicial das matrizes está em andamento. Deixe esta janela aberta.")
    print("Para encerrar, pressione Ctrl+C.")
    if os.environ.get("DUARTE_NO_BROWSER")!="1":threading.Timer(1.2,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:print("\nEncerrando o painel.")
    finally:server.server_close()

if __name__=="__main__":main()
