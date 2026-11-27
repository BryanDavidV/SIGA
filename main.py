from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import select, Session

from database import SessionDep, engine, criar_banco_tabelas
from models import Usuario, Administrador, Quarto, Reserva, Ocorrencia


@asynccontextmanager
async def lifespan(app: FastAPI):
    criar_banco_tabelas()

    with Session(engine) as session:
        admin_existente = session.exec(
            select(Usuario).where(Usuario.email == "admin@siga.local")).first()

        if not admin_existente:
            admin_user = Usuario(
                nome="admin",
                email="admin@local",
                senha="admin",
                tipo="admin",
                status="ativo")

            session.add(admin_user)
            session.commit()
            session.refresh(admin_user)

            admin_perfil = Administrador(
                cargo="Administrador Geral",
                id_usuario=admin_user.id)

            session.add(admin_perfil)
            session.commit()

    yield


app = FastAPI(
    title="SIGA - Sistema Integrado de Gerenciamento do Alojamento",
    lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def obter_usuario_logado(request: Request, session: SessionDep) -> Usuario | None:
    user_id = request.cookies.get("siga_user_id")

    if not user_id:
        return None

    try:
        uid = int(user_id)
    except ValueError:
        return None

    return session.get(Usuario, uid)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)

    if not usuario:
        return RedirectResponse(url="/login", status_code=303)

    total_quartos = len(session.exec(select(Quarto)).all())

    quartos_livres = len(session.exec(
        select(Quarto).where(Quarto.status == "livre")).all())

    quartos_ocupados = len(session.exec(
        select(Quarto).where(Quarto.status == "ocupado")).all())

    quartos_manutencao = len(session.exec(
        select(Quarto).where(Quarto.status == "manutencao")).all())

    reservas_ativas = session.exec(
        select(Reserva).where(Reserva.status == "ativa")).all()

    ocorrencias_abertas = session.exec(
        select(Ocorrencia).where(Ocorrencia.status == "aberta")).all()

    quartos = session.exec(
        select(Quarto).order_by(Quarto.bloco, Quarto.numero)).all()

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "usuario": usuario,
            "total_quartos": total_quartos,
            "quartos_livres": quartos_livres,
            "quartos_ocupados": quartos_ocupados,
            "quartos_manutencao": quartos_manutencao,
            "reservas_ativas": reservas_ativas,
            "ocorrencias_abertas": ocorrencias_abertas,
            "quartos": quartos
            })