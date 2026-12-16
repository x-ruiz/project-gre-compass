"""Per-account storage: one database directory per signed-in account (Spec 25)."""
import contextvars
import hashlib
import shutil
import sqlite3
import threading
from collections.abc import MutableMapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import db


@dataclass
class Tenant:
    key: str
    dir: Path
    conn: sqlite3.Connection
    user: dict | None = None


current: contextvars.ContextVar[Tenant | None] = contextvars.ContextVar("tenant", default=None)


class Tenants:
    """Opens and caches each account's database; keeps the account registry."""

    def __init__(self, root: Path, auth_on: bool):
        self.root, self.auth_on = Path(root), auth_on
        self._cache: dict[str, Tenant] = {}
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)
        self.reg = sqlite3.connect(str(self.root / "accounts.db"), check_same_thread=False)
        self.reg.row_factory = sqlite3.Row
        self.reg.execute("CREATE TABLE IF NOT EXISTS account (sub TEXT PRIMARY KEY, email TEXT NOT NULL, name TEXT, dir TEXT NOT NULL, created_at TEXT NOT NULL)")

    def _open(self, key: str, path: Path, user: dict | None) -> Tenant:
        with self._lock:
            if key not in self._cache:
                self._cache[key] = Tenant(key, path, db.open_db(path), user)
            return self._cache[key]

    def local(self) -> Tenant:
        return self._open("local", self.root, None)

    def for_account(self, sub: str) -> Tenant | None:
        row = self.reg.execute("SELECT * FROM account WHERE sub=?", (sub,)).fetchone()
        if row is None:
            return None
        return self._open(row["dir"], self.root / "users" / row["dir"], {"sub": sub, "email": row["email"], "name": row["name"]})

    def sign_up(self, sub: str, email: str, name: str) -> Tenant:
        existing = self.for_account(sub)
        if existing:
            return existing
        d = hashlib.sha256(sub.encode()).hexdigest()[:16]
        first = self.reg.execute("SELECT COUNT(*) FROM account").fetchone()[0] == 0
        path = self.root / "users" / d
        path.mkdir(parents=True, exist_ok=True)
        if first:
            self._adopt_legacy(path)
        with self.reg:
            self.reg.execute("INSERT INTO account (sub,email,name,dir,created_at) VALUES (?,?,?,?,?)",
                             (sub, email, name, d, datetime.now().isoformat(timespec="seconds")))
        return self.for_account(sub)

    def _adopt_legacy(self, dest: Path) -> None:
        """Copy (never move) pre-login data to the first account (Spec 25 REQ-07)."""
        old = self.root / "gre.db"
        if not old.is_file() or (dest / "gre.db").exists():
            return
        src = sqlite3.connect(str(old))
        dst = sqlite3.connect(str(dest / "gre.db"))
        src.backup(dst)
        src.close(); dst.close()
        for sub in ("uploads", "backups"):
            if (self.root / sub).is_dir():
                shutil.copytree(self.root / sub, dest / sub, dirs_exist_ok=True)

    def resolve(self) -> Tenant:
        """The current request's account; outside a request, the local tenant when sign-in is off."""
        t = current.get()
        if t is not None:
            return t
        if self.auth_on:
            raise RuntimeError("no account in this context")
        return self.local()

    def dir_for_email(self, email: str) -> Path | None:
        row = self.reg.execute("SELECT dir FROM account WHERE lower(email)=lower(?)", (email,)).fetchone()
        return self.root / "users" / row["dir"] if row else None


class ConnProxy:
    """Stands in for a sqlite connection; resolves to the current account's connection."""

    def __init__(self, tenants: "Tenants"):
        self._t = tenants

    def __getattr__(self, name):
        return getattr(self._t.resolve().conn, name)

    def __enter__(self):
        return self._t.resolve().conn.__enter__()

    def __exit__(self, *exc):
        return self._t.resolve().conn.__exit__(*exc)


class DirProxy:
    """Stands in for the data directory path of the current account."""

    def __init__(self, tenants: "Tenants"):
        self._t = tenants

    def __truediv__(self, other):
        return self._t.resolve().dir / other

    def __fspath__(self):
        return str(self._t.resolve().dir)

    def __str__(self):
        return self.__fspath__()


class PerAccount(MutableMapping):
    """A dict that is separate for each account (used for the plan job state)."""

    def __init__(self, tenants: "Tenants", factory):
        self._t, self._factory, self._d = tenants, factory, {}

    def mine(self) -> dict:
        return self._mine()

    def _mine(self) -> dict:
        k = self._t.resolve().key
        if k not in self._d:
            self._d[k] = self._factory()
        return self._d[k]

    def __getitem__(self, k): return self._mine()[k]
    def __setitem__(self, k, v): self._mine()[k] = v
    def __delitem__(self, k): del self._mine()[k]
    def __iter__(self): return iter(self._mine())
    def __len__(self): return len(self._mine())
