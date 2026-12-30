"""Shared repository layer so FastAPI routers & LangGraph agents reuse safe DB/transaction logic."""
from typing import Generic, TypeVar
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

ModelT = TypeVar("ModelT")


class DuplicateRecordError(Exception):
    """Raised when a unique constraint prevents inserting a duplicate record."""


class BaseRepository(Generic[ModelT]):
    def __init__(self, db: Session, model: type[ModelT]) -> None:
        self.db = db
        self.model = model

    def get(self, record_id: str) -> ModelT | None:
        return self.db.get(self.model, record_id)

    def create(self, obj: ModelT) -> ModelT:
        self.db.add(obj)
        try:
            self.db.commit()
            self.db.refresh(obj)
            return obj
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateRecordError(f"Duplicate {self.model.__tablename__} record prevented.") from exc

    def delete(self, obj: ModelT) -> None:
        self.db.delete(obj)
        self.db.commit()
