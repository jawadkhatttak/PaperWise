from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import MissingData
from app.db import models as m

T = TypeVar("T", bound=m.Base)


def lookup(session: Session, model: type[T], **filters) -> T:
    row = session.scalar(select(model).filter_by(**filters))
    if row is None:
        details = ", ".join(f"{k}={v}" for k, v in filters.items())
        raise MissingData(f"No {model.__tablename__} row with {details}. Run 'import-catalog' first.")
    return row


def upsert(session: Session, model: type[T], keys: dict, values: dict) -> T:
    row = session.scalar(select(model).filter_by(**keys))
    if row is None:
        row = model(**keys, **values)
        session.add(row)
    else:
        for name, value in values.items():
            setattr(row, name, value)
    session.flush()
    return row


def upsert_source(session: Session, key: str, **values) -> m.SourceDocument:
    return upsert(session, m.SourceDocument, {"key": key}, values)
