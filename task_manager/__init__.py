"""Single-owner, bounded SQLite task queue. Never replays work on recovery."""

from collections import deque
import json
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from engines import EngineError


class TaskManager:
    def __init__(self, path, engines=(), *, parallel=False):
        self._engines = {}
        for engine in engines:
            if engine.name in self._engines:
                raise ValueError("duplicate_engine")
            self._engines[engine.name] = engine
        self._gate = threading.Condition()
        self._pending = deque()
        self._stopping = False
        self._threads = []
        self._active = {}
        self._maintenance = set()

        # A separate SQLite lock file covers the lifetime of the manager. A
        # second API or MCP process must not mark another worker's jobs failed.
        self._owner = None
        self._db = None
        try:
            if str(path) != ":memory:":
                path = Path(path).resolve()
                path.parent.mkdir(parents=True, exist_ok=True)
                self._owner = sqlite3.connect(str(path) + ".owner.sqlite", timeout=0,
                                              check_same_thread=False)
                try:
                    self._owner.execute("BEGIN EXCLUSIVE")
                except sqlite3.OperationalError:
                    raise ValueError("queue_already_owned") from None
            self._db = sqlite3.connect(path, check_same_thread=False)
            self._db.row_factory = sqlite3.Row
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS cluster_tasks (
                   task_id TEXT PRIMARY KEY, engine TEXT, model TEXT, status TEXT,
                   created REAL, updated REAL, error TEXT, result TEXT
                );
                CREATE TABLE IF NOT EXISTS cluster_events (
                   task_id TEXT, status TEXT, timestamp REAL, error TEXT
                );
                CREATE INDEX IF NOT EXISTS task_events ON cluster_events(task_id);
            """)
            with self._db:
                ids = self._db.execute(
                    "SELECT task_id FROM cluster_tasks WHERE status IN ('queued','running')"
                ).fetchall()
                for row in ids:
                    self._record(row[0], "failed", "interrupted")
        except BaseException:
            self._disconnect()
            raise
        for name in self._engines if parallel else [None]:
            t = threading.Thread(target=self._worker, args=(name,), daemon=True)
            t.start()
            self._threads.append(t)

    def _disconnect(self):
        if self._db is not None:
            self._db.close()
        if self._owner is not None:
            self._owner.close()

    def engines(self):
        return [e.describe() for e in self._engines.values()]

    def _resolve(self, engine):
        if not isinstance(engine, str) or engine not in self._engines:
            raise EngineError("engine_not_allowed")
        if self._stopping:
            raise EngineError("queue_closed")
        return self._engines[engine]

    def models(self, engine):
        return self._resolve(engine).models()

    def _change(self, engine, model, load):
        with self._gate:
            adapter = self._resolve(engine)
            if self._maintenance or self._pending or self._active:
                raise EngineError("engine_busy")
            self._maintenance.add(engine)
        try:
            return adapter.load(model) if load else adapter.unload(model)
        finally:
            with self._gate:
                self._maintenance.remove(engine)
                self._gate.notify_all()

    def load(self, engine, model):
        return self._change(engine, model, True)

    def unload(self, engine, model):
        return self._change(engine, model, False)

    def _record(self, task_id, status, error=None, result=None):
        now = time.time()
        self._db.execute(
            "UPDATE cluster_tasks SET status=?, updated=?, error=?, result=? WHERE task_id=?",
            (status, now, error, json.dumps(result) if result is not None else None, task_id))
        self._db.execute("INSERT INTO cluster_events VALUES(?,?,?,?)",
                         (task_id, status, now, error))

    def submit(self, engine, model, prompt, timeout=60, *, tools=None, messages=None):
        with self._gate:
            adapter = self._resolve(engine)
            if self._maintenance:
                raise EngineError("engine_busy")
            if len(self._pending) >= 32:
                raise EngineError("queue_full")
            if not isinstance(prompt, str) or (messages is not None and not isinstance(messages, list)):
                raise EngineError("invalid_messages")
            history = list(messages or [])
            if prompt:
                history.append({"role": "user", "content": prompt})
            prepared = adapter.prepare(model, history, tools, timeout)
            task_id = str(uuid.uuid4())
            with self._db:
                self._db.execute(
                    "INSERT INTO cluster_tasks(task_id,engine,model,created) VALUES(?,?,?,?)",
                    (task_id, engine, model, time.time()))
                self._record(task_id, "queued")
            self._pending.append((task_id, engine, prepared, timeout))
            self._gate.notify_all()
            return self.status(task_id)

    def _worker(self, dedicated):
        def pick():
            return next((job for job in self._pending if dedicated in (None, job[1])), None)

        while True:
            with self._gate:
                self._gate.wait_for(lambda: self._stopping or pick() is not None)
                if self._stopping:
                    return
                job = pick()
                self._pending.remove(job)
                task_id, name, prepared, timeout = job
                stop = self._active[task_id] = threading.Event()
                with self._db:
                    self._record(task_id, "running")
            try:
                result = self._engines[name].run(prepared, timeout, stop)
                state, error = "succeeded", None
            except EngineError as exc:
                error = str(exc)
                state = "timed_out" if error == "timed_out" else "failed"
                result = None
            except Exception:
                state, error, result = "failed", "engine_failure", None
            finally:
                del prepared, job
            with self._gate, self._db:
                self._active.pop(task_id)
                if not stop.is_set():
                    self._record(task_id, state, error, result)
                self._gate.notify_all()

    def status(self, task_id):
        with self._gate:
            if not isinstance(task_id, str):
                raise KeyError("unknown_task")
            row = self._db.execute(
                "SELECT task_id,engine,model,status,created,updated,error FROM cluster_tasks "
                "WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                raise KeyError("unknown_task")
            return dict(row)

    def result(self, task_id):
        with self._gate:
            status = self.status(task_id)
            raw = self._db.execute("SELECT result FROM cluster_tasks WHERE task_id=?",
                                   (task_id,)).fetchone()[0]
            result = json.loads(raw) if raw is not None else {}
            return {"task_id": task_id, "status": status["status"], "error": status["error"],
                    "result": result.get("content"), "tool_calls": result.get("tool_calls", [])}

    def logs(self, task_id):
        with self._gate:
            self.status(task_id)
            return [dict(r) for r in self._db.execute(
                "SELECT status,timestamp,error FROM cluster_events WHERE task_id=? ORDER BY rowid",
                (task_id,))]

    def cancel(self, task_id):
        with self._gate, self._db:
            if self.status(task_id)["status"] in ("queued", "running"):
                if task_id in self._active:
                    self._active[task_id].set()
                else:
                    self._pending = deque(job for job in self._pending if job[0] != task_id)
                self._record(task_id, "canceled")
                self._gate.notify_all()
            return self.status(task_id)

    def close(self):
        with self._gate:
            if self._stopping:
                return
            self._stopping = True
            for task_id in list(self._active) + [j[0] for j in self._pending]:
                self.cancel(task_id)
            self._gate.notify_all()
            self._gate.wait_for(lambda: not self._maintenance)
        for thread in self._threads:
            thread.join()
        with self._gate:
            self._disconnect()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
