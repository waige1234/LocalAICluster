"""Local operator trust store. A discovered address never grants authorization."""
from contextlib import contextmanager
import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3
import time
from uuid import UUID

LINKS = frozenset({"local", "usb", "lan", "wifi", "ethernet", "wan"})


def canonical_id(node_id: str) -> str:
    if not isinstance(node_id, str) or len(node_id) != 36:
        raise ValueError("expected a node UUID")
    parsed = UUID(node_id)
    if not parsed.int or str(parsed) != node_id.lower():
        raise ValueError("expected a non-zero node UUID")
    return str(parsed)


def _digest(token: str) -> bytes:
    if not isinstance(token, str) or len(token) != 64 or not token.isascii():
        raise PermissionError("invalid node credential")
    return hashlib.sha256(token.encode("ascii")).digest()


class Registry:
    """SQLite-backed operator pairing and authenticated heartbeat storage."""

    def __init__(self, path: str | Path, *, ttl_s: int = 60):
        if type(ttl_s) is not int or not 1 <= ttl_s <= 3600:
            raise ValueError("invalid heartbeat lifetime")
        if str(path) == ":memory:":
            raise ValueError("a persistent, private file path is required")
        self.path = Path(path).resolve()
        self.ttl_s = ttl_s
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS paired_nodes(
                    node_id TEXT PRIMARY KEY, digest BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS node_links(
                    node_id TEXT NOT NULL REFERENCES paired_nodes ON DELETE CASCADE,
                    link TEXT NOT NULL, last_seen REAL NOT NULL,
                    PRIMARY KEY (node_id, link)
                );
            """)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=3)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def pair(self, node_id: str) -> str:
        """Operator only. Return a random credential once, refusing overwrites."""
        node_id = canonical_id(node_id)
        token = secrets.token_hex(32)
        try:
            with self._db() as db:
                db.execute("INSERT INTO paired_nodes VALUES(?,?)", (node_id, _digest(token)))
        except sqlite3.IntegrityError:
            raise ValueError("revoke existing pairing before replacing it") from None
        return token

    @staticmethod
    def _check(db, node_id, token) -> bool:
        result = db.execute("SELECT digest FROM paired_nodes WHERE node_id=?", (node_id,)).fetchone()
        return result is not None and hmac.compare_digest(result[0], _digest(token))

    def authenticate(self, node_id: str, token: str) -> bool:
        try:
            with self._db() as db:
                return self._check(db, canonical_id(node_id), token)
        except (ValueError, PermissionError):
            return False

    def register(self, node_id: str, link: str, token: str) -> None:
        node_id = canonical_id(node_id)
        if link not in LINKS:
            raise ValueError("unknown link")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self._check(db, node_id, token):
                raise PermissionError("invalid node credential")
            db.execute("""
                INSERT INTO node_links VALUES(?,?,?)
                ON CONFLICT(node_id, link) DO UPDATE SET last_seen=excluded.last_seen
            """, (node_id, link, time.time()))

    def revoke(self, node_id: str) -> bool:
        """Remove credentials and every link in one transaction."""
        with self._db() as db:
            return bool(db.execute("DELETE FROM paired_nodes WHERE node_id=?",
                                   (canonical_id(node_id),)).rowcount)

    def nodes(self) -> list[dict]:
        now = time.time()
        nodes = {}
        with self._db() as db:
            rows = db.execute("""
                SELECT node_id, link, last_seen FROM paired_nodes
                LEFT JOIN node_links USING(node_id) ORDER BY node_id, link
            """)
            for uid, link, last_seen in rows:
                node = nodes.setdefault(uid, {"node_id": uid, "online": False, "links": []})
                if link is not None:
                    live = 0 <= now - last_seen < self.ttl_s
                    node["online"] |= live
                    node["links"].append({"link": link, "online": live, "last_seen": last_seen})
        return list(nodes.values())
