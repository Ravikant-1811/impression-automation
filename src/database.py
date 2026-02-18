"""Persist SERP rows. Always CSV; also PostgreSQL when DATABASE_URL is set."""
import csv
from pathlib import Path

import config

FIELDS = ["timestamp", "engine", "keyword", "location", "rank", "title", "link", "is_target"]

DDL = """
CREATE TABLE IF NOT EXISTS serp_results (
    id         BIGSERIAL PRIMARY KEY,
    timestamp  TIMESTAMPTZ NOT NULL,
    engine     TEXT NOT NULL,
    keyword    TEXT NOT NULL,
    location   TEXT NOT NULL,
    rank       INTEGER,
    title      TEXT,
    link       TEXT,
    is_target  BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS serp_keyword_time ON serp_results (keyword, timestamp DESC);
"""


class Store:
    def __init__(self, csv_path=None):
        self.csv_path = Path(csv_path or config.ROOT / "data" / "results.csv")
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._new = not self.csv_path.exists()
        self._f = open(self.csv_path, "a", newline="", encoding="utf-8")
        self._w = csv.DictWriter(self._f, fieldnames=FIELDS)
        if self._new:
            self._w.writeheader()

        self.conn = None
        if config.DATABASE_URL:
            import psycopg
            self.conn = psycopg.connect(config.DATABASE_URL, autocommit=True)
            self.conn.execute(DDL)

    def write(self, rows):
        for row in rows:
            self._w.writerow(row)
        self._f.flush()

        if self.conn:
            with self.conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO serp_results"
                    " (timestamp, engine, keyword, location, rank, title, link, is_target)"
                    " VALUES (%(timestamp)s, %(engine)s, %(keyword)s, %(location)s,"
                    " %(rank)s, %(title)s, %(link)s, %(is_target)s)", rows)

    def close(self):
        self._f.close()
        if self.conn:
            self.conn.close()
