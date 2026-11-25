import json
from typing import Any, List, Optional
from pgvector.sqlalchemy import Vector
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import dialect as pg_dialect


class AdaptiveVector(Vector):
    """
    SQLAlchemy Type for Vector embeddings.
    - When PostgreSQL has the 'vector' extension enabled (e.g. in Docker with pgvector/pgvector:pg16),
      this produces native VECTOR(dim) with native PGVector operators (<=> cosine distance, etc.).
    - In development environments where the vector extension is not compiled into PostgreSQL,
      or when using SQLite, it falls back to TEXT/JSON so schema migrations and operations
      succeed seamlessly without crashing.
    """

    _has_extension: Optional[bool] = None

    @classmethod
    def check_extension(cls, bind) -> bool:
        """Checks if PostgreSQL has the pgvector extension installed and activated."""
        if cls._has_extension is not None:
            return cls._has_extension
        try:
            with bind.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
                conn.commit()
            cls._has_extension = True
        except Exception:
            cls._has_extension = False
        return cls._has_extension

    @classmethod
    def set_has_extension(cls, value: bool):
        cls._has_extension = value

    def get_col_spec(self, **kw: Any) -> str:
        if self._has_extension:
            return f"VECTOR({self.dim})" if self.dim is not None else "VECTOR"
        return "TEXT"

    def bind_processor(self, dialect: Any) -> Any:
        native_proc = super().bind_processor(dialect)

        def process(value: Any) -> Any:
            if value is None:
                return None
            if self._has_extension:
                return native_proc(value)
            if isinstance(value, (list, tuple)):
                return json.dumps(list(value))
            return str(value)

        return process

    def result_processor(self, dialect: Any, coltype: Any) -> Any:
        native_proc = super().result_processor(dialect, coltype)

        def process(value: Any) -> Optional[List[float]]:
            if value is None:
                return None
            if self._has_extension:
                res = native_proc(value)
                if hasattr(res, "tolist"):
                    return res.tolist()
                return res
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except Exception:
                    return value
            return value

        return process
