from typing import Annotated

from fastapi import Depends
from sqlalchemy import event
from sqlmodel import SQLModel, Session, create_engine


nome_banco = "siga.db"
caminho_banco = f"sqlite:///{nome_banco}"

engine = create_engine(
    caminho_banco,
    connect_args={"check_same_thread": False, "timeout": 30},
)


@event.listens_for(engine, "connect")
def configurar_sqlite(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def criar_banco_tabelas():
    SQLModel.metadata.create_all(engine)


def get_sessao():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_sessao)]
