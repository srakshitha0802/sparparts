"""SQLite database initialization and query layer for SmartSpare AI."""

import sqlite3
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUTS_DIR = BASE_DIR / "outputs"
DB_PATH = BASE_DIR / "smartspare.db"


def get_db_connection() -> sqlite3.Connection:
    """Return a SQLite connection with Row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(force_reload: bool = False) -> dict:
    """Create and populate SQLite tables from data/ and outputs/ CSVs."""
    if DB_PATH.exists() and not force_reload:
        return get_db_status()

    conn = sqlite3.connect(DB_PATH)
    loaded_tables = {}

    for csv_path in sorted(DATA_DIR.glob("*.csv")):
        table_name = csv_path.stem
        df = pd.read_csv(csv_path)
        df.to_sql(table_name, conn, if_exists="replace", index=False)
        loaded_tables[table_name] = len(df)

    for out_name in ["demand_forecasts", "forecast_model_metrics", "inventory_risk_analysis"]:
        out_path = OUTPUTS_DIR / f"{out_name}.csv"
        if out_path.exists():
            df = pd.read_csv(out_path)
            df.to_sql(out_name, conn, if_exists="replace", index=False)
            loaded_tables[out_name] = len(df)

    conn.commit()
    conn.close()
    return {"db_path": str(DB_PATH), "tables": loaded_tables, "total_tables": len(loaded_tables)}


def get_db_status() -> dict:
    """Return table names and row counts from smartspare.db."""
    if not DB_PATH.exists():
        return init_db(force_reload=True)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    tables = [
        r[0]
        for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
    ]
    counts = {}
    for t in tables:
        counts[t] = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    conn.close()
    return {"db_path": str(DB_PATH), "tables": counts, "total_tables": len(counts)}


def query_df(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Execute a read-only SQL query and return a DataFrame."""
    if not DB_PATH.exists():
        init_db(force_reload=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()
