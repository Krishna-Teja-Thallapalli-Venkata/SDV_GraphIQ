import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "feedback.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS issue_feedback (
            id TEXT PRIMARY KEY,
            issue_type TEXT,
            source_service TEXT,
            target_service TEXT,
            tier TEXT,
            confidence REAL,
            confirmed BOOL,
            override_used BOOL DEFAULT 0,
            pr_merged BOOL DEFAULT 0,
            root_cause_match BOOL DEFAULT NULL,
            estimated_cost_prevented REAL DEFAULT NULL,
            created_at TEXT,
            updated_at TEXT
        )
    """)
    # migrate: add new columns to existing DBs that predate this schema
    for col, defn in [
        ("pr_merged", "BOOL DEFAULT 0"),
        ("root_cause_match", "BOOL DEFAULT NULL"),
        ("estimated_cost_prevented", "REAL DEFAULT NULL"),
    ]:
        try:
            conn.execute(f"ALTER TABLE issue_feedback ADD COLUMN {col} {defn}")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
    return conn


def record_feedback(issue_id, confirmed, override_used=False):
    conn = get_conn()
    now = datetime.utcnow().isoformat()
    conn.execute("""
        INSERT INTO issue_feedback (id, issue_type, source_service, target_service, tier, confidence, confirmed, override_used, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET confirmed=excluded.confirmed, updated_at=excluded.updated_at, override_used=excluded.override_used
    """, (issue_id, "", "", "", "", 0.0, confirmed, override_used, now, now))
    conn.commit()
    conn.close()


def update_issue_details(issue_id, issue_type, source_service, target_service, tier, confidence):
    conn = get_conn()
    conn.execute("""
        UPDATE issue_feedback SET issue_type=?, source_service=?, target_service=?, tier=?, confidence=?
        WHERE id=?
    """, (issue_type, source_service, str(target_service), tier, confidence, issue_id))
    conn.commit()
    conn.close()


def update_outcome(issue_id, pr_merged=None, root_cause_match=None, estimated_cost_prevented=None):
    """Record post-merge outcome fields for a confirmed issue."""
    conn = get_conn()
    now = datetime.utcnow().isoformat()
    fields, vals = [], []
    if pr_merged is not None:
        fields.append("pr_merged=?"); vals.append(int(pr_merged))
    if root_cause_match is not None:
        fields.append("root_cause_match=?"); vals.append(int(root_cause_match))
    if estimated_cost_prevented is not None:
        fields.append("estimated_cost_prevented=?"); vals.append(float(estimated_cost_prevented))
    if fields:
        fields.append("updated_at=?"); vals.append(now)
        vals.append(issue_id)
        conn.execute(f"UPDATE issue_feedback SET {', '.join(fields)} WHERE id=?", vals)
        conn.commit()
    conn.close()


def get_feedback_stats():
    """Return recalibration summary: counts + per-type precision."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT issue_type, confirmed, root_cause_match FROM issue_feedback "
        "WHERE issue_type != '' AND issue_type IS NOT NULL"
    ).fetchall()
    conn.close()

    total_confirmed = sum(1 for r in rows if r["confirmed"])
    total_rejected = sum(1 for r in rows if not r["confirmed"])
    by_type = {}
    for r in rows:
        t = r["issue_type"]
        if t not in by_type:
            by_type[t] = {"confirmed": 0, "rejected": 0, "root_cause_match": 0}
        if r["confirmed"]:
            by_type[t]["confirmed"] += 1
        else:
            by_type[t]["rejected"] += 1
        if r["root_cause_match"]:
            by_type[t]["root_cause_match"] += 1

    recalibrated = recalibrate_confidence(by_type)
    return {
        "total_confirmed": total_confirmed,
        "total_rejected": total_rejected,
        "by_type": by_type,
        "recalibrated_weights": recalibrated,
    }


def recalibrate_confidence(by_type):
    """Compute per-type precision from feedback. Returns adjusted weight per type.

    precision = confirmed / (confirmed + rejected)  — capped at 0.95, floor 0.05.
    Only types with >= 3 feedback entries are recalibrated; others keep weight 1.0 (no adjustment).
    """
    weights = {}
    for issue_type, counts in by_type.items():
        total = counts["confirmed"] + counts["rejected"]
        if total < 3:
            weights[issue_type] = 1.0  # not enough data
            continue
        precision = counts["confirmed"] / total
        weights[issue_type] = round(max(0.05, min(0.95, precision)), 3)
    return weights


def get_all_feedback():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM issue_feedback ORDER BY updated_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def log_override():
    conn = get_conn()
    now = datetime.utcnow().isoformat()
    conn.execute("""
        INSERT INTO issue_feedback (id, confirmed, override_used, created_at, updated_at)
        VALUES ('override_' || ?, 1, 1, ?, ?)
    """, (now, now, now))
    conn.commit()
    conn.close()
