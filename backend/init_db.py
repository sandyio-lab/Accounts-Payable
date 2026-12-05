from sqlalchemy import inspect, text

from database import Base, get_engine
import models  # noqa: F401 - registers the table models on Base.metadata


def initialize_database() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("vendors")}
    if "bank_account_last4" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE vendors ADD COLUMN bank_account_last4 VARCHAR(4)")
            )


if __name__ == "__main__":
    initialize_database()
    print("Database schema is ready.")
