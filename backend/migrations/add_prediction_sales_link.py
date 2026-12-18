
"""
Safe migration for prediction-linked sales records.

- Makes prepared_qty nullable.
- Adds prediction_item_id if missing.
- Adds its foreign key if missing.
- Adds an index if missing.
- Preserves all existing service records.
"""

from sqlalchemy import text
from backend.app.database import engine


def migrate():
    with engine.begin() as connection:

        # Confirm that the required tables already exist.
        connection.execute(text("""
            DO $$
            BEGIN
                IF to_regclass('daily_item_records') IS NULL THEN
                    RAISE EXCEPTION
                        'daily_item_records table does not exist';
                END IF;

                IF to_regclass('prediction_items') IS NULL THEN
                    RAISE EXCEPTION
                        'prediction_items table does not exist';
                END IF;
            END
            $$;
        """))

        # Existing historical records are preserved.
        connection.execute(text("""
            ALTER TABLE daily_item_records
            ALTER COLUMN prepared_qty DROP NOT NULL;
        """))

        connection.execute(text("""
            ALTER TABLE daily_item_records
            ADD COLUMN IF NOT EXISTS prediction_item_id INTEGER;
        """))

        # Add the foreign key only if this relationship is not
        # already defined, regardless of its existing constraint name.
        connection.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint c
                    WHERE c.conrelid =
                        'daily_item_records'::regclass
                      AND c.confrelid =
                        'prediction_items'::regclass
                      AND c.contype = 'f'
                      AND EXISTS (
                          SELECT 1
                          FROM unnest(c.conkey) AS k(attnum)
                          JOIN pg_attribute a
                            ON a.attrelid = c.conrelid
                           AND a.attnum = k.attnum
                          WHERE a.attname = 'prediction_item_id'
                      )
                ) THEN
                    ALTER TABLE daily_item_records
                    ADD CONSTRAINT
                        fk_daily_item_records_prediction_item
                    FOREIGN KEY (prediction_item_id)
                    REFERENCES prediction_items(id);
                END IF;
            END
            $$;
        """))

        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS
            ix_daily_item_records_prediction_item_id
            ON daily_item_records(prediction_item_id);
        """))

    print("Migration completed successfully.")
    print("Existing service records were preserved.")


if __name__ == "__main__":
    migrate()
