import os


def connect():
    import psycopg
    from psycopg.rows import dict_row
    if os.getenv("DATABASE_URL"):
        return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5)
    return psycopg.connect(host="127.0.0.1", port=55432, user="postgres",
                           password=os.environ["POSTGRES_PASSWORD"], row_factory=dict_row)
