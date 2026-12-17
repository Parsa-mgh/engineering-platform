"""Single-server API authentication using the revision SQLite database."""
from __future__ import annotations
import hashlib,hmac,os,secrets,uuid
from datetime import datetime,timedelta,timezone
from core import store
def hash_password(pw):
    salt=os.urandom(16); digest=hashlib.pbkdf2_hmac("sha256",pw.encode("utf-8"),salt,200_000)
    return digest.hex(),salt.hex()
def verify_password(pw,hash,salt):
    try:
        actual=hashlib.pbkdf2_hmac("sha256",pw.encode("utf-8"),bytes.fromhex(salt),200_000).hex()
        return hmac.compare_digest(actual,hash)
    except (ValueError,TypeError): return False
def _ensure_users():
    store.init_db()
    with store._connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,
          pw_hash TEXT NOT NULL,pw_salt TEXT NOT NULL,api_key TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL)""")
def create_user(email,pw):
    _ensure_users(); user_id=str(uuid.uuid4()); api_key=secrets.token_urlsafe(32); pw_hash,salt=hash_password(pw)
    with store._connect() as db:
        db.execute("INSERT INTO users(id,email,pw_hash,pw_salt,api_key,created_at) VALUES(?,?,?,?,?,?)",
          (user_id,email.lower().strip(),pw_hash,salt,api_key,store._now()))
    return {"user_id":user_id,"api_key":api_key}
def authenticate(api_key):
    _ensure_users()
    with store._connect() as db:
        row=db.execute("SELECT id AS user_id,email,api_key,created_at FROM users WHERE api_key=?",(api_key,)).fetchone()
    return dict(row) if row else None
def get_user_by_email(email):
    _ensure_users()
    with store._connect() as db:
        row=db.execute("SELECT id AS user_id,email,pw_hash,pw_salt,api_key FROM users WHERE email=?",(email.lower().strip(),)).fetchone()
    return dict(row) if row else None
def make_token(user_id):
    secret=os.getenv("PID_SECRET_KEY")
    if not secret: raise RuntimeError("PID_SECRET_KEY must be configured before issuing tokens")
    expiry=int((datetime.now(timezone.utc)+timedelta(hours=12)).timestamp()); payload=f"{user_id}.{expiry}"
    signature=hmac.new(secret.encode(),payload.encode(),hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"
def read_token(token):
    secret=os.getenv("PID_SECRET_KEY")
    if not secret: return None
    try:
        user_id,expiry_text,signature=token.split(".",2); expiry=int(expiry_text); payload=f"{user_id}.{expiry_text}"
        expected=hmac.new(secret.encode(),payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected) or expiry<=int(datetime.now(timezone.utc).timestamp()): return None
        _ensure_users()
        with store._connect() as db: row=db.execute("SELECT id AS user_id,email,api_key,created_at FROM users WHERE id=?",(user_id,)).fetchone()
        return dict(row) if row else None
    except (ValueError,TypeError): return None

def get_user_by_id(user_id):
    _ensure_users()
    with store._connect() as db:
        row=db.execute("SELECT id AS user_id,email FROM users WHERE id=?",(user_id,)).fetchone()
    return dict(row) if row else None
