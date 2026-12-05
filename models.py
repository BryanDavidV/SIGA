from datetime import date
from typing import Union

from sqlmodel import Field, SQLModel, Relationship


class Usuario(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str = Field(index=True)
    email: str = Field(index=True, unique=True)
    senha: str
    tipo: str = Field(default="estudante", index=True)
    status: str = Field(default="ativo")

    estudante: Union["Estudante", None] = Relationship(back_populates="usuario")
    administrador: Union["Administrador", None] = Relationship(back_populates="usuario")
    ocorrencias: list["Ocorrencia"] = Relationship(back_populates="usuario")


class Administrador(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    cargo: str = Field(default="Administrador")
    id_usuario: int = Field(foreign_key="usuario.id", unique=True)

    usuario: Usuario | None = Relationship(back_populates="administrador")


class Estudante(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    matricula: str = Field(index=True, unique=True)
    curso: str
    turma: str
    telefone: str = Field(default="")
    id_usuario: int = Field(foreign_key="usuario.id", unique=True)

    usuario: Usuario | None = Relationship(back_populates="estudante")
    reservas: list["Reserva"] = Relationship(back_populates="estudante")


class Quarto(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    numero: str = Field(index=True)
    sala: str = Field(index=True)
    capacidade: int = Field(default=1, ge=1)
    tipo: str = Field(default="compartilhado")
    status: str = Field(default="livre", index=True)

    reservas: list["Reserva"] = Relationship(back_populates="quarto")
    ocorrencias: list["Ocorrencia"] = Relationship(back_populates="quarto")


class Reserva(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    data_inicio: date
    data_fim: date | None = None
    status: str = Field(default="ativa", index=True)
    id_estudante: int = Field(foreign_key="estudante.id")
    id_quarto: int = Field(foreign_key="quarto.id")

    estudante: Estudante | None = Relationship(back_populates="reservas")
    quarto: Quarto | None = Relationship(back_populates="reservas")


class Ocorrencia(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    descricao: str
    data: date = Field(default_factory=date.today)
    tipo: str = Field(default="manutencao")
    status: str = Field(default="aberta", index=True)
    id_usuario: int = Field(foreign_key="usuario.id")
    id_quarto: int | None = Field(default=None, foreign_key="quarto.id")

    usuario: Usuario | None = Relationship(back_populates="ocorrencias")
    quarto: Quarto | None = Relationship(back_populates="ocorrencias")
