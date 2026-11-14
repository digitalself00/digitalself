import os
import time
from urllib.parse import urlparse, urlunparse
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from src.BE.constant.config import settings

Base = declarative_base()


def ensure_database_exists(database_url: str):
    """
    Connects to the maintenance 'postgres' database and creates the target
    database if it does not already exist.
    """
    try:
        parsed = urlparse(database_url)
        target_db = parsed.path.lstrip("/")

        # Skip if target database is empty or is already the default 'postgres' db
        if not target_db or target_db == "postgres":
            return

        # Build maintenance connection URL to 'postgres'
        maint_parsed = parsed._replace(path="/postgres")
        maintenance_url = urlunparse(maint_parsed)

        maint_engine = create_engine(
            maintenance_url,
            isolation_level="AUTOCOMMIT",
            connect_args={"connect_timeout": 5},
        )
        with maint_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :dbname"),
                {"dbname": target_db},
            ).scalar()

            if not exists:
                print(f"[DigitalSelf DB] Database '{target_db}' does not exist. Creating it now...")
                conn.execute(text(f'CREATE DATABASE "{target_db}"'))
                print(f"[DigitalSelf DB] Database '{target_db}' created successfully.")
            else:
                print(f"[DigitalSelf DB] Database '{target_db}' verified.")
        maint_engine.dispose()
    except Exception as e:
        print(f"[DigitalSelf DB Auto-Provision Notice] {e}")


def get_engine_and_session():
    database_url = settings.DATABASE_URL
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)

    is_postgres = database_url.startswith("postgresql")

    if is_postgres:
        # Step 1: Ensure the database exists on the PostgreSQL server
        ensure_database_exists(database_url)

        # Step 2: Connect with retries
        max_retries = int(os.getenv("DB_CONNECT_RETRIES", "10"))
        retry_delay = int(os.getenv("DB_CONNECT_DELAY", "2"))
        last_exception = None

        for attempt in range(1, max_retries + 1):
            try:
                engine = create_engine(
                    database_url,
                    pool_pre_ping=True,
                    pool_size=10,
                    max_overflow=20,
                    connect_args={"connect_timeout": 5},
                )
                with engine.connect() as conn:
                    pass
                print(
                    f"[DigitalSelf DB] Successfully connected to PostgreSQL at "
                    f"{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
                )
                return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)
            except Exception as e:
                last_exception = e
                if attempt < max_retries:
                    print(
                        f"[DigitalSelf DB] Connection attempt {attempt}/{max_retries} failed ({e}). "
                        f"Retrying in {retry_delay}s..."
                    )
                    time.sleep(retry_delay)

        # Fallback handling if all retries exhausted
        fallback = os.getenv("USE_SQLITE_FALLBACK", "False").lower() in ("true", "1", "yes")
        if fallback:
            sqlite_url = "sqlite:///./digitalself.db"
            print(f"\n[DigitalSelf DB Warning] Could not connect to PostgreSQL after {max_retries} attempts ({last_exception}).")
            print(f"[DigitalSelf DB Notice] Falling back to local SQLite ({sqlite_url}) for development.\n")
            fallback_engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})
            return fallback_engine, sessionmaker(autocommit=False, autoflush=False, bind=fallback_engine)
        else:
            raise last_exception

    # Default SQLite
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


engine, SessionLocal = get_engine_and_session()


def get_db():
    """FastAPI dependency for database session lifecycle."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
