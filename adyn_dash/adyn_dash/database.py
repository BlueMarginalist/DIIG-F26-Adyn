"""Where the data comes from: the live Postgres database, or synthetic demo data.

Both backends answer the same question (`fetch(source, cfg)`), so the analyses never know which one they
are talking to. Connection changes select another database with a compatible schema; SQL overrides may be needed for structural differences.
"""
from __future__ import annotations

import os
from decimal import Decimal

import pandas as pd

from .config import Config
from .source import Source, SourceUnavailable


# Connection variables, as in the team's connection snippet (load_dotenv + os.environ["DB_HOST"], ...)
DB_VARIABLES = {"host": "DB_HOST", "port": "DB_PORT", "dbname": "DB_NAME", "user": "DB_USER", "password": "DB_PASSWORD"}


class PostgresBackend:
    """Read-only Postgres connection. Credentials come from DB_HOST, DB_PORT, DB_NAME, DB_USER and
    DB_PASSWORD, read from a .env file (load_dotenv) or the environment."""

    def __init__(self, cfg: Config | None = None, env_file=None):
        cfg = cfg or Config()
        # Imports stay here so the demo and the tests work without database packages.
        import psycopg
        if env_file is not None:
            # Explicit files select the whole connection; never mix with stale shell settings.
            from pathlib import Path
            from dotenv import dotenv_values
            path = Path(env_file).expanduser()
            if not path.is_file():
                raise ValueError("Database environment file does not exist")
            settings = dotenv_values(path, interpolate=False)
        else:
            try:  # a .env in the working folder, as in the team's snippet; real environment values win
                from dotenv import load_dotenv
                load_dotenv(override=False)
            except ImportError:
                pass
            settings = os.environ
        missing = [v for k, v in DB_VARIABLES.items() if k != "port" and not settings.get(v)]
        if missing:
            raise ValueError("Missing environment variables: " + ", ".join(missing))
        schema = cfg.database_schema or settings.get("DB_SCHEMA")
        self.conn = psycopg.connect(
            **{k: settings[v] for k, v in DB_VARIABLES.items() if k != "port"},
            port=settings.get("DB_PORT") or "5432",
            options="-c default_transaction_read_only=on", connect_timeout=cfg.connect_timeout,
        )
        self.conn.autocommit = True
        if schema:
            try:
                from psycopg import sql
                with self.conn.cursor() as cursor:
                    cursor.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            except Exception:
                self.conn.close()
                raise

    def fetch(self, source: Source, cfg: Config) -> pd.DataFrame:
        sql = source.sql(cfg)
        # Only queries with named parameters are interpolated, so literal % signs elsewhere are safe.
        params = cfg.params() if "%(" in sql else None
        from psycopg.errors import UndefinedTable
        try:
            with self.conn.cursor() as cursor:
                cursor.execute(sql, params)
                columns = [col.name for col in cursor.description]
                return _tidy(pd.DataFrame(cursor.fetchall(), columns=columns))
        except UndefinedTable as error:
            raise SourceUnavailable(source.key, "missing_relation") from error

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class DemoBackend:
    """Synthetic data. Each module supplies its own demo tables, named like its sources."""

    def __init__(self, modules):
        self._modules = {m.name: m for m in modules}
        self._demo: dict = {}

    def fetch(self, source: Source, cfg: Config) -> pd.DataFrame:
        if source.module not in self._demo:
            self._demo[source.module] = self._modules[source.module].demo_sources(cfg)
        tables = self._demo[source.module]
        if source.name not in tables:
            raise KeyError(f"No demo data for source {source.key}")
        return tables[source.name].copy()

    def close(self) -> None:
        pass


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Decimal columns from Postgres become floats."""
    for c in df.columns:
        if df[c].dtype == object:
            vals = df[c].dropna()
            if len(vals) and all(isinstance(v, (Decimal, int, float)) and not isinstance(v, bool) for v in vals):
                df[c] = pd.to_numeric(df[c])
    return df
