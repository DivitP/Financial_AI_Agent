"""Durable local jobs with persisted steps, events, retry, and cancellation."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from financial_ai.storage.database import Database
from financial_ai.quotas import Quotas, QuotaExceeded
from financial_ai.workflow.failures import failure_reason


JobStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
StepHandler = Callable[[str], None]


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class Job:
    id: UUID
    run_id: UUID
    status: JobStatus
    attempt: int


@dataclass(frozen=True)
class JobEvent:
    id: int
    job_id: UUID
    kind: str
    payload: dict[str, object]
    created_at: datetime


class LocalResearchJobRunner:
    """Executes small local jobs synchronously; workers may call the same API later."""

    lanes = ("collect", "analyze", "report")

    def __init__(self, database: Database, *, max_attempts: int = 3) -> None:
        self.database = database
        self.max_attempts = max_attempts
        self.quotas = Quotas(database)

    def create(
        self,
        run_id: UUID,
        payload: dict[str, object] | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> Job:
        job = Job(id=uuid4(), run_id=run_id, status="pending", attempt=0)
        if connection is not None:
            self._insert(connection, job, payload)
            return job
        with self.database.transaction() as connection:
            self._insert(connection, job, payload)
        return job

    def recover(self) -> list[UUID]:
        """Return interrupted/failed jobs to pending when retry budget permits."""
        recovered: list[UUID] = []
        with self.database.transaction() as connection:
            connection.execute("UPDATE jobs SET attempt=attempt WHERE 0")
            rows = connection.execute(
                """SELECT j.id, j.run_id, j.attempt FROM jobs j
                JOIN research_runs r ON r.id=j.run_id
                WHERE j.status IN ('running', 'failed') AND r.status NOT IN ('cancelled','completed')
                AND j.id=(SELECT id FROM jobs WHERE run_id=j.run_id ORDER BY created_at DESC, id DESC LIMIT 1)"""
            ).fetchall()
            for row in rows:
                if (
                    connection.execute(
                        "SELECT COUNT(*) FROM jobs WHERE status='pending'"
                    ).fetchone()[0]
                    >= self.quotas.settings.max_pending_jobs
                ):
                    break
                job_id = UUID(row["id"])
                if int(row["attempt"]) >= self.max_attempts:
                    continue
                connection.execute(
                    "UPDATE jobs SET status = 'pending', updated_at = ? WHERE id = ?",
                    (_now(), str(job_id)),
                )
                connection.execute(
                    "UPDATE research_runs SET status='pending' WHERE id=?", (row["run_id"],)
                )
                self._event(connection, job_id, "recovered", {"retry_state": "pending"})
                recovered.append(job_id)
        return recovered

    def cancel(self, job_id: UUID) -> bool:
        return self._cancel("id", job_id)

    def cancel_run(self, run_id: UUID) -> bool:
        return self._cancel("run_id", run_id)

    def _cancel(self, field: Literal["id", "run_id"], ident: UUID) -> bool:
        with self.database.transaction() as db:
            db.execute("UPDATE jobs SET attempt=attempt WHERE 0")
            query = (
                "SELECT id,run_id FROM jobs WHERE id=?"
                if field == "id"
                else "SELECT id,run_id FROM jobs WHERE run_id=? ORDER BY created_at DESC,id DESC LIMIT 1"
            )
            row = db.execute(query, (str(ident),)).fetchone()
            if (
                not row
                or not db.execute(
                    "UPDATE jobs SET status='cancelled', updated_at=? WHERE id=? AND status IN ('pending','running')",
                    (_now(), row["id"]),
                ).rowcount
            ):
                return False
            db.execute(
                "UPDATE research_runs SET status='cancelled' WHERE id=? AND status IN ('pending','running')",
                (row["run_id"],),
            )
            db.execute(
                "UPDATE job_steps SET status='cancelled', updated_at=? WHERE job_id=? AND status='running'",
                (_now(), row["id"]),
            )
            self._event(db, UUID(row["id"]), "cancelled", {"percentage": 0})
            return True

    def run(self, job_id: UUID, handler: StepHandler | None = None) -> Job:
        from contextlib import closing
        from financial_ai.observability import observe

        with closing(self.database.connect()) as connection:
            row = connection.execute(
                "SELECT traceparent FROM jobs WHERE id=?", (str(job_id),)
            ).fetchone()
        with self.quotas.context(self._job(job_id).run_id):
            with observe("workflow", "research", parent=row[0] if row else None):
                return self._run(job_id, handler)

    def _run(self, job_id: UUID, handler: StepHandler | None = None) -> Job:
        with self.database.transaction() as connection:
            connection.execute("UPDATE jobs SET attempt=attempt WHERE 0")
            row = connection.execute(
                "SELECT run_id, status, attempt FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown job: {job_id}")
            if row["status"] in {"cancelled", "completed", "running"}:
                return Job(job_id, UUID(row["run_id"]), row["status"], int(row["attempt"]))
            if row["status"] == "failed" and connection.execute(
                "SELECT id FROM jobs WHERE run_id=? ORDER BY created_at DESC,id DESC LIMIT 1",
                (row["run_id"],),
            ).fetchone()["id"] != str(job_id):
                return Job(job_id, UUID(row["run_id"]), "failed", int(row["attempt"]))
            if row["attempt"] >= self.max_attempts:
                raise QuotaExceeded("Job retry attempts")
            if (
                connection.execute("SELECT COUNT(*) FROM jobs WHERE status='running'").fetchone()[0]
                >= self.quotas.settings.max_running_jobs
            ):
                raise QuotaExceeded("Running jobs", 1)
            connection.execute(
                "UPDATE jobs SET status = 'running', attempt = attempt + 1, updated_at = ? WHERE id = ?",
                (_now(), str(job_id)),
            )
            self._event(connection, job_id, "started", {"percentage": 0})
            connection.execute(
                "UPDATE research_runs SET status='running' WHERE id=? AND status!='cancelled'",
                (str(row["run_id"]),),
            )

        try:
            for index, lane in enumerate(self.lanes, start=1):
                percentage = index * 100 // len(self.lanes)
                with self.database.connect() as connection:
                    completed = connection.execute(
                        "SELECT status FROM job_steps WHERE job_id=? AND lane=?",
                        (str(job_id), lane),
                    ).fetchone()
                if completed and completed["status"] == "completed":
                    continue
                with self.database.transaction() as connection:
                    if not self._active_step(connection, job_id):
                        return self._job(job_id)
                    connection.execute(
                        """
                        INSERT INTO job_steps(job_id, lane, status, percentage, updated_at)
                        VALUES (?, ?, 'running', ?, ?)
                        ON CONFLICT(job_id, lane) DO UPDATE SET status='running', percentage=excluded.percentage,
                            updated_at=excluded.updated_at
                        """,
                        (str(job_id), lane, percentage - 1, _now()),
                    )
                    self._event(
                        connection, job_id, "progress", {"lane": lane, "percentage": percentage - 1}
                    )
                if handler:
                    from financial_ai.observability import observe

                    with observe("node", lane):
                        self.quotas.charge("calls")
                        handler(lane)
                with self.database.transaction() as connection:
                    if not self._active_step(connection, job_id):
                        return self._job(job_id)
                    run_status = connection.execute(
                        "SELECT status FROM research_runs WHERE id=?", (str(row["run_id"]),)
                    ).fetchone()
                    if run_status and run_status["status"] == "failed":
                        raise RuntimeError("Research has failed required lanes")
                    connection.execute(
                        "UPDATE job_steps SET status='completed', percentage=?, updated_at=? WHERE job_id=? AND lane=?",
                        (percentage, _now(), str(job_id), lane),
                    )
                    self._event(
                        connection, job_id, "progress", {"lane": lane, "percentage": percentage}
                    )
            with self.database.transaction() as connection:
                if not connection.execute(
                    "UPDATE jobs SET status='completed', updated_at=? WHERE id=? AND status='running'",
                    (_now(), str(job_id)),
                ).rowcount:
                    return self._job(job_id)
                run = connection.execute(
                    "SELECT status FROM research_runs WHERE id=?", (str(row["run_id"]),)
                ).fetchone()
                if run and run["status"] == "failed":
                    raise RuntimeError("Research has failed required lanes")
                self._event(connection, job_id, "completed", {"percentage": 100})
                connection.execute(
                    "UPDATE research_runs SET status='completed' WHERE id=? AND status!='cancelled'",
                    (str(row["run_id"]),),
                )
        except Exception as error:
            with self.database.transaction() as connection:
                if not connection.execute(
                    "UPDATE jobs SET status='failed', error_message=?, updated_at=? WHERE id=? AND status='running'",
                    (failure_reason(error), _now(), str(job_id)),
                ).rowcount:
                    return self._job(job_id)
                connection.execute(
                    "UPDATE research_runs SET status='failed' WHERE id=? AND status!='cancelled'",
                    (str(row["run_id"]),),
                )
                connection.execute(
                    "UPDATE job_steps SET status='failed', updated_at=? WHERE job_id=? AND status='running'",
                    (_now(), str(job_id)),
                )
                self._event(
                    connection,
                    job_id,
                    "failed",
                    {
                        "retry_state": "budget_exhausted"
                        if isinstance(error, QuotaExceeded)
                        or self._job(job_id).attempt >= self.max_attempts
                        else "available",
                        "warning": failure_reason(error),
                    },
                )
        return self._job(job_id)

    def events_after(self, job_id: UUID, last_event_id: int = 0) -> list[JobEvent]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT id, kind, payload_json, created_at FROM job_events WHERE job_id=? AND id>? ORDER BY id",
                (str(job_id), last_event_id),
            ).fetchall()
        return [
            JobEvent(
                id=int(row["id"]),
                job_id=job_id,
                kind=row["kind"],
                payload=json.loads(row["payload_json"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def cleanup(self, *, older_than: timedelta) -> int:
        cutoff = (datetime.now(UTC) - older_than).isoformat()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM jobs WHERE status IN ('completed', 'cancelled') AND updated_at < ?",
                (cutoff,),
            )
            return cursor.rowcount

    @staticmethod
    def _active_step(connection, job_id):
        # Acquire the database writer lock before checking a competing cancellation.
        connection.execute("UPDATE jobs SET attempt=attempt WHERE 0")
        return (
            connection.execute("SELECT status FROM jobs WHERE id=?", (str(job_id),)).fetchone()[
                "status"
            ]
            == "running"
        )

    def _job(self, job_id: UUID) -> Job:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT run_id, status, attempt FROM jobs WHERE id=?", (str(job_id),)
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown job: {job_id}")
        return Job(job_id, UUID(row["run_id"]), row["status"], int(row["attempt"]))

    @staticmethod
    def _event(connection, job_id: UUID, kind: str, payload: dict[str, object]) -> None:
        from financial_ai.observability import insert_event

        row = connection.execute("SELECT run_id FROM jobs WHERE id=?", (str(job_id),)).fetchone()
        if row:
            insert_event(
                connection,
                run_id=row[0],
                kind="job",
                component=payload.get("lane", "research"),
                outcome=kind,
            )
        connection.execute(
            "INSERT INTO job_events(job_id, kind, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (str(job_id), kind, json.dumps(payload, sort_keys=True), _now()),
        )

    def _insert(
        self, connection: sqlite3.Connection, job: Job, payload: dict[str, object] | None
    ) -> None:
        from financial_ai.observability import traceparent

        connection.execute("UPDATE jobs SET attempt=attempt WHERE 0")
        if (
            connection.execute("SELECT COUNT(*) FROM jobs WHERE status='pending'").fetchone()[0]
            >= self.quotas.settings.max_pending_jobs
        ):
            raise QuotaExceeded("Pending research queue", 5)
        connection.execute(
            """
            INSERT INTO jobs(id, run_id, kind, status, attempt, payload_json, created_at, updated_at)
            VALUES (?, ?, 'research', 'pending', 0, ?, ?, ?)
            """,
            (
                str(job.id),
                str(job.run_id),
                json.dumps(payload or {}, sort_keys=True),
                _now(),
                _now(),
            ),
        )
        connection.execute("UPDATE jobs SET traceparent=? WHERE id=?", (traceparent(), str(job.id)))
        self._event(connection, job.id, "queued", {"percentage": 0})
        connection.execute("INSERT INTO job_outbox(job_id) VALUES (?)", (str(job.id),))
