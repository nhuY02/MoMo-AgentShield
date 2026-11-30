"""Small SQL migration runner: transaction + checksums + PostgreSQL advisory lock.

Run as the separate migration owner. Already-applied files cannot silently change.
"""

import hashlib
from pathlib import Path

import psycopg

from .settings import Settings

MIGRATION_DIR = Path(__file__).resolve().parents[2] / "migrations"


def migrate(database_url: str, migration_dir: Path = MIGRATION_DIR) -> list[str]:
    files = sorted(migration_dir.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    if not files:
        raise RuntimeError("No SQL migrations found")
    applied = []
    with psycopg.connect(
        database_url, connect_timeout=Settings().db_connect_timeout_seconds
    ) as conn:
        # This lock coordinates concurrent migration processes for this database.
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('agentshield.migrations', 0))")
        conn.execute("CREATE SCHEMA IF NOT EXISTS agentshield")
        conn.execute("REVOKE ALL ON SCHEMA agentshield FROM PUBLIC")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agentshield.schema_migrations (
                filename text PRIMARY KEY,
                sha256 text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
            )
        """)
        existing = dict(conn.execute(
            "SELECT filename, sha256 FROM agentshield.schema_migrations"
        ).fetchall())
        if set(existing) - {path.name for path in files}:
            raise RuntimeError("Applied migrations are missing from this checkout")
        for path in files:
            raw = path.read_bytes()
            # Normalize checkout line endings: Windows and Linux must agree.
            script = raw.decode("utf-8-sig").replace("\r\n", "\n")
            digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
            if path.name in existing:
                if existing[path.name] != digest:
                    raise RuntimeError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(script, prepare=False)
            conn.execute(
                "INSERT INTO agentshield.schema_migrations (filename, sha256) VALUES (%s, %s)",
                (path.name, digest),
            )
            applied.append(path.name)
    return applied


def main() -> None:
    settings = Settings()
    if settings.migration_database_url is None:
        raise RuntimeError("AGENTSHIELD_MIGRATION_DATABASE_URL is required")
    applied = migrate(settings.migration_database_url.get_secret_value())
    print(f"Migrations applied: {len(applied)}")


if __name__ == "__main__":
    main()
