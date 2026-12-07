"""初始化 MySQL 库表：python scripts/init_db.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db  # noqa: E402


def main():
    sql = (Path(__file__).resolve().parent.parent / "sql" / "schema.sql").read_text(
        encoding="utf-8"
    )
    conn = db.get_conn(database=None)
    try:
        with conn.cursor() as cur:
            for statement in sql.split(";"):
                if statement.strip():
                    cur.execute(statement)
        conn.commit()
        print("[OK] chatroom 库表已就绪")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
