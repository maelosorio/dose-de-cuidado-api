import os

from sqlmodel import Session, SQLModel, create_engine

import models  # noqa: F401

# No Render, DATABASE_URL aponta para o PostgreSQL.
# No PC, sem essa variável, continua usando o SQLite.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///dose_de_cuidado.db")

engine = create_engine(DATABASE_URL)


def criar_tabelas():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session