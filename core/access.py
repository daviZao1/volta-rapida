"""
Contas e direitos de uso (quem pode analisar).

Regra: toda conta nova ganha FREE_CREDITS análises. "Análise" = abrir uma sessão NOVA; cada arquivo
é identificado por um hash, então reabrir/comparar/baixar relatório de uma sessão já analisada é grátis.
Plano por tempo (semanal/mensal/anual) = ilimitado até vencer; pacote = soma análises e não vence.

Dois "lojistas" com a mesma interface:
  - LocalStore  -> arquivo JSON (testes e uso no PC). Some ao reiniciar o servidor na nuvem.
  - SupabaseStore -> produção: Supabase Auth + Postgres (infra/supabase/schema.sql). A decisão de
    descontar a análise é tomada NO BANCO (função consume_analysis), não no app.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config.plans import FREE_CREDITS, PLANS


class AccessError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc)


def summarize(ent: dict) -> dict:
    """Estado legível de um direito: ativo por tempo? quantas análises restam?"""
    exp = ent.get("expires_at")
    exp_dt = datetime.fromisoformat(exp) if exp else None
    active = bool(exp_dt and exp_dt > _now())
    plan = ent.get("plan", "teste")
    if not active and plan not in ("teste", "pacote"):
        plan = "pacote" if int(ent.get("credits", 0)) > 0 else "teste"
    return {"plan": plan,
            "credits": int(ent.get("credits", 0)), "expires_at": exp_dt if active else None,
            "unlimited": active, "used": int(ent.get("used", 0))}


# ----------------------------------------------------------------------------- local
class LocalStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {"users": {}}

    def _save(self, db: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(db, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _hash(pw: str, salt: str) -> str:
        return hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()

    def sign_up(self, email: str, password: str, name: str = "") -> dict:
        email = email.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise AccessError("E-mail inválido.")
        if len(password) < 8:
            raise AccessError("A senha precisa ter pelo menos 8 caracteres.")
        with self._lock:
            db = self._load()
            if any(u["email"] == email for u in db["users"].values()):
                raise AccessError("Já existe uma conta com esse e-mail. Use Entrar.")
            uid = secrets.token_hex(8)
            salt = secrets.token_hex(16)
            db["users"][uid] = {"id": uid, "email": email, "name": name.strip(), "salt": salt,
                                "pw": self._hash(password, salt), "created_at": _now().isoformat(),
                                "ent": {"plan": "teste", "credits": FREE_CREDITS, "expires_at": None, "used": 0},
                                "analyses": {}, "purchases": []}
            self._save(db)
        return {"id": uid, "email": email, "name": name.strip()}

    def sign_in(self, email: str, password: str) -> dict:
        email = email.strip().lower()
        db = self._load()
        for u in db["users"].values():
            if u["email"] == email and secrets.compare_digest(u["pw"], self._hash(password, u["salt"])):
                return {"id": u["id"], "email": u["email"], "name": u.get("name", "")}
        raise AccessError("E-mail ou senha incorretos.")

    def access(self, user: dict) -> dict:
        u = self._load()["users"].get(user["id"])
        if not u:
            raise AccessError("Conta não encontrada.")
        return summarize(u["ent"])

    def already(self, user: dict, file_hash: str) -> bool:
        u = self._load()["users"].get(user["id"], {})
        return file_hash in u.get("analyses", {})

    def consume(self, user: dict, file_hash: str, label: str = "") -> dict:
        """Desconta uma análise (se o arquivo for novo). Retorna {"ok", "reason", "free"}."""
        with self._lock:
            db = self._load()
            u = db["users"].get(user["id"])
            if not u:
                return {"ok": False, "reason": "sem_conta"}
            if file_hash in u["analyses"]:
                return {"ok": True, "free": True}
            st = summarize(u["ent"])
            if st["unlimited"]:
                pass
            elif u["ent"]["credits"] > 0:
                u["ent"]["credits"] -= 1
            else:
                return {"ok": False, "reason": "sem_creditos"}
            u["ent"]["used"] = u["ent"].get("used", 0) + 1
            u["analyses"][file_hash] = {"at": _now().isoformat(), "label": label}
            self._save(db)
        return {"ok": True, "free": False}

    def grant(self, user: dict, plan_id: str, provider: str = "teste", ref: str = "") -> dict:
        """Libera um plano (no modo local: botão de teste; em produção quem chama é o webhook do pagamento)."""
        plan = PLANS[plan_id]
        with self._lock:
            db = self._load()
            u = db["users"][user["id"]]
            ent = u["ent"]
            if plan["kind"] == "credits":
                ent["credits"] = int(ent.get("credits", 0)) + plan["credits"]
                if not summarize(ent)["unlimited"]:
                    ent["plan"] = "pacote"
            else:
                cur = datetime.fromisoformat(ent["expires_at"]) if ent.get("expires_at") else None
                start = cur if cur and cur > _now() else _now()
                ent["expires_at"] = (start + timedelta(days=plan["days"])).isoformat()
                ent["plan"] = plan_id
            u["purchases"].append({"plan": plan_id, "provider": provider, "ref": ref, "at": _now().isoformat()})
            self._save(db)
        return summarize(ent)

    def history(self, user: dict) -> list[dict]:
        u = self._load()["users"].get(user["id"], {})
        return sorted(({"hash": h, **v} for h, v in u.get("analyses", {}).items()), key=lambda r: r["at"],
                      reverse=True)

    def delete_account(self, user: dict) -> None:
        with self._lock:
            db = self._load()
            db["users"].pop(user["id"], None)
            self._save(db)


# ----------------------------------------------------------------------------- supabase
class SupabaseStore:
    """Produção. Precisa de SUPABASE_URL e SUPABASE_ANON_KEY (st.secrets ou variável de ambiente)."""

    def __init__(self, url: str, anon_key: str):
        self.url = url.rstrip("/")
        self.key = anon_key

    def _req(self, method, path, body=None, token=None):
        req = urllib.request.Request(self.url + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("apikey", self.key)
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", f"Bearer {token or self.key}")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("msg") or e.reason
            except Exception:
                msg = e.reason
            raise AccessError(str(msg))

    def _user(self, j) -> dict:
        u = j.get("user") or {}
        return {"id": u.get("id"), "email": u.get("email"), "token": j.get("access_token"),
                "refresh": j.get("refresh_token"), "name": (u.get("user_metadata") or {}).get("name", "")}

    def sign_up(self, email, password, name=""):
        j = self._req("POST", "/auth/v1/signup", {"email": email, "password": password, "data": {"name": name}})
        if not j.get("access_token"):
            raise AccessError("Conta criada. Confirme o e-mail que enviamos e depois clique em Entrar.")
        return self._user(j)

    def sign_in(self, email, password):
        return self._user(self._req("POST", "/auth/v1/token?grant_type=password",
                                    {"email": email, "password": password}))

    def access(self, user):
        return summarize(self._req("POST", "/rest/v1/rpc/my_access", {}, user["token"]) or {})

    def already(self, user, file_hash):
        rows = self._req("GET", f"/rest/v1/analyses?select=id&file_hash=eq.{file_hash}", None, user["token"])
        return bool(rows)

    def consume(self, user, file_hash, label=""):
        return self._req("POST", "/rest/v1/rpc/consume_analysis", {"p_hash": file_hash, "p_label": label},
                         user["token"])

    def grant(self, user, plan_id, provider="teste", ref=""):
        raise AccessError("Em produção os planos são liberados pelo pagamento (webhook), não pelo app.")

    def history(self, user):
        return self._req("GET", "/rest/v1/analyses?select=file_hash,label,created_at&order=created_at.desc",
                         None, user["token"]) or []

    def delete_account(self, user):
        self._req("POST", "/rest/v1/rpc/delete_my_account", {}, user["token"])


def file_hash(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()[:24]


def telemetry_hash(tel: dict) -> str:
    g = tel.get("gps") or {}
    t, lat = g.get("t") or [0], g.get("lat") or [0]
    sig = json.dumps([tel.get("utc"), tel.get("video_duration_s"), tel.get("device"), len(t), t[-1], lat[0], lat[-1]])
    return file_hash(sig)


def make_store(mode: str, secrets_map: dict | None = None):
    s = secrets_map or {}
    if mode == "supabase":
        url = s.get("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
        key = s.get("SUPABASE_ANON_KEY") or os.environ.get("SUPABASE_ANON_KEY")
        if not (url and key):
            raise AccessError("ACCESS_MODE=supabase, mas faltam SUPABASE_URL e SUPABASE_ANON_KEY.")
        return SupabaseStore(url, key)
    if mode == "local":
        return LocalStore(Path(__file__).resolve().parent.parent / "data" / "accounts" / "accounts.json")
    return None
