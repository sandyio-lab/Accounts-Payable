from sqlalchemy import inspect, text

from database import Base, get_engine
import models  # noqa: F401 - registers the table models on Base.metadata


def initialize_database() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("vendors")}
    uploaded_file_columns = {
        column["name"] for column in inspect(engine).get_columns("uploaded_files")
    }
    with engine.begin() as connection:
        if "bank_account_last4" not in columns:
            connection.execute(
                text("ALTER TABLE vendors ADD COLUMN bank_account_last4 VARCHAR(4)")
            )
        if "file_data" not in uploaded_file_columns:
            connection.execute(
                text("ALTER TABLE uploaded_files ADD COLUMN file_data BYTEA")
            )
        if "mime_type" not in uploaded_file_columns:
            connection.execute(
                text("ALTER TABLE uploaded_files ADD COLUMN mime_type VARCHAR(100)")
            )
        if "file_name" not in uploaded_file_columns:
            connection.execute(
                text("ALTER TABLE uploaded_files ADD COLUMN file_name VARCHAR(255)")
            )


if __name__ == "__main__":
    initialize_database()
    print("Database schema is ready.")
