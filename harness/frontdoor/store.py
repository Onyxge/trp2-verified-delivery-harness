"""The front door's memory: one SQLite file (WAL mode) under var/state/.

Three tables, each keyed by the id that makes a repeat recognisable:

    messages    webhook-id  -> the HTTP answer we gave   (never act twice on one message)
    orders      run_id:order_id   -> the order and its state  (the same order twice is one order)
    deliveries  run_id:request_id -> the first answer we gave  (the same request twice changes nothing)

Ids are scoped by run: a scenario run again sends the same order and request ids
(seen 16 Dec, problem P-009), and a new run must start clean.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

ORDER_STATES = ("queued", "discovering", "building", "testing", "deploying", "live", "failed")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    webhook_id   TEXT PRIMARY KEY,
    path         TEXT NOT NULL,
    status       INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    body         BLOB NOT NULL,
    at           REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    order_key   TEXT PRIMARY KEY,
    order_id    TEXT NOT NULL,
    run_id      TEXT,
    kind        TEXT NOT NULL,
    product_id  TEXT NOT NULL,
    order_json  TEXT NOT NULL,
    answer_json TEXT NOT NULL,
    state       TEXT NOT NULL,
    stage       TEXT,
    note        TEXT,
    release     TEXT,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
    request_key  TEXT PRIMARY KEY,
    request_id   TEXT NOT NULL,
    run_id       TEXT,
    product_id   TEXT NOT NULL,
    kind         TEXT NOT NULL,
    virtual_now  TEXT,
    payload_json TEXT NOT NULL,
    answer_json  TEXT NOT NULL,
    version      TEXT,
    received_at  REAL NOT NULL,
    answered_at  REAL NOT NULL,
    final_json   TEXT
);
"""


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(_SCHEMA)

    def _one(self, sql: str, args: tuple) -> sqlite3.Row | None:
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _many(self, sql: str, args: tuple) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _run(self, sql: str, args: tuple) -> int:
        with self._lock:
            return self._db.execute(sql, args).rowcount

    # ---- messages (webhook-id) -------------------------------------------------
    def seen_message(self, webhook_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM messages WHERE webhook_id = ?", (webhook_id,))

    def remember_message(self, webhook_id: str, path: str, status: int, content_type: str, body: bytes) -> None:
        self._run(
            "INSERT OR IGNORE INTO messages VALUES (?, ?, ?, ?, ?, ?)",
            (webhook_id, path, status, content_type, body, time.time()),
        )

    # ---- orders -----------------------------------------------------------------
    @staticmethod
    def order_key(run_id: str | None, order_id: str) -> str:
        return f"{run_id or '-'}:{order_id}"

    def get_order(self, order_id: str, run_id: str | None = None) -> dict[str, Any] | None:
        """The order in this run; without a run, the newest order with this id."""
        if run_id is not None:
            row = self._one("SELECT * FROM orders WHERE order_key = ?", (self.order_key(run_id, order_id),))
        else:
            row = self._one("SELECT * FROM orders WHERE order_id = ? ORDER BY created_at DESC LIMIT 1", (order_id,))
        return dict(row) if row else None

    def product_for_run(self, run_id: str) -> str | None:
        """The product a run is about: the product of its first order (the new_product order)."""
        row = self._one("SELECT product_id FROM orders WHERE run_id = ? ORDER BY created_at LIMIT 1", (run_id,))
        return row["product_id"] if row else None

    def latest_run(self) -> str | None:
        row = self._one("SELECT run_id FROM orders ORDER BY created_at DESC LIMIT 1", ())
        return row["run_id"] if row else None

    def add_order(self, order: dict[str, Any], product_id: str, answer: dict[str, Any]) -> bool:
        """Insert a new order. False if this run already has this order_id (a repeat)."""
        now = time.time()
        return 1 == self._run(
            "INSERT INTO orders (order_key, order_id, run_id, kind, product_id, order_json, answer_json,"
            " state, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?)"
            " ON CONFLICT(order_key) DO NOTHING",   # a repeat is ignored; a missing field still raises
            (
                self.order_key(order.get("run_id"), order["order_id"]),
                order["order_id"],
                order.get("run_id"),
                order["kind"],
                product_id,
                json.dumps(order),
                json.dumps(answer),
                now,
                now,
            ),
        )

    def set_order_state(
        self,
        order_key: str,
        state: str,
        stage: str | None = None,
        note: str | None = None,
        release: str | None = None,
    ) -> None:
        if state not in ORDER_STATES:
            raise ValueError(f"unknown order state {state!r}")
        self._run(
            "UPDATE orders SET state = ?, stage = ?, note = ?, release = COALESCE(?, release), updated_at = ?"
            " WHERE order_key = ?",
            (state, stage, note, release, time.time(), order_key),
        )

    # ---- deliveries -------------------------------------------------------------
    def get_delivery(self, request_key: str) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM deliveries WHERE request_key = ?", (request_key,))
        return dict(row) if row else None

    def add_delivery(self, request_key: str, run_id: str | None, request: dict[str, Any],
                     answer: dict[str, Any], received_at: float) -> None:
        self._run(
            "INSERT INTO deliveries (request_key, request_id, run_id, product_id, kind, virtual_now,"
            " payload_json, answer_json, version, received_at, answered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(request_key) DO NOTHING",
            (
                request_key,
                request["request_id"],
                run_id,
                request["product_id"],
                request["kind"],
                request.get("virtual_now"),
                json.dumps(request.get("payload")),
                json.dumps(answer),
                answer.get("served_by_version"),
                received_at,
                time.time(),
            ),
        )

    # ---- after a restart -------------------------------------------------------------
    def interrupted_orders(self, run_id: str) -> list[dict[str, Any]]:
        """Orders of this run that were mid-way (not live, not failed) when the process stopped."""
        rows = self._many("SELECT * FROM orders WHERE run_id = ? AND state IN"
                          " ('queued', 'discovering', 'building', 'testing', 'deploying') ORDER BY created_at", (run_id,))
        return [dict(r) for r in rows]

    def unfinished_deliveries(self, run_id: str) -> list[dict[str, Any]]:
        """Deliveries of this run answered 'deferred' for time whose background work never finished."""
        rows = self._many("SELECT * FROM deliveries WHERE run_id = ? AND final_json IS NULL"
                          " AND answer_json LIKE '%still working, will finish in the background%'", (run_id,))
        return [dict(r) for r in rows]

    def finish_delivery(self, request_key: str, final: dict[str, Any]) -> None:
        """Record how a deferred delivery ended. The first answer stays what repeats get."""
        self._run("UPDATE deliveries SET final_json = ? WHERE request_key = ?", (json.dumps(final), request_key))
