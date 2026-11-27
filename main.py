from contextlib import asynccontextmanager
import hashlib

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from database import SessionDep, criar_banco_tabelas, engine
from models import Administrador, Ocorrencia, Quarto, Reserva, Usuario


def hash_senha(senha: str) -> str:
    salt = "siga_salt_2026"
    return hashlib.sha256((salt + senha).encode("utf-8")).hexdigest()


def verificar_senha(senha: str, hash_armazenado: str) -> bool:
    return hash_senha(senha) == hash_armazenado


@asynccontextmanager
async def lifespan(app: FastAPI):
    criar_banco_tabelas()

    with Session(engine) as session:
        admin_existente = session.exec(
            select(Usuario).where(Usuario.email == "admin@siga.local")
        ).first()
        if not admin_existente:
            admin_user = Usuario(
                nome="admin",
                email="admin@local",
                senha=hash_senha("admin"),
                tipo="admin",
                status="ativo",
            )
            session.add(admin_user)
            session.commit()
            session.refresh(admin_user)
            admin_perfil = Administrador(
                cargo="Administrador Geral",
                id_usuario=admin_user.id,
            )
            session.add(admin_perfil)
            session.commit()
    yield


app = FastAPI(
    title="SIGA - Sistema Integrado de Gerenciamento do Alojamento",
    lifespan=lifespan,
)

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


@app.get("/login", response_class=HTMLResponse)
async def pagina_login(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"erro": None},
    )


@app.post("/login")
async def fazer_login(
    request: Request,
    session: SessionDep,
    email: str = Form(...),
    senha: str = Form(...),
):
    usuario = session.exec(
        select(Usuario).where(Usuario.email == email.strip())
    ).first()
    if not usuario or not verificar_senha(senha, usuario.senha):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"erro": "E-mail ou senha inválidos."},
            status_code=401,
        )
    if usuario.status != "ativo":
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"erro": "Usuário inativo."},
            status_code=403,
        )
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(key="siga_user_id", value=str(usuario.id), httponly=True)
    return response


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("siga_user_id")
    return response


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)

    total_quartos = len(session.exec(select(Quarto)).all())
    quartos_livres = len(
        session.exec(select(Quarto).where(Quarto.status == "livre")).all()
    )
    quartos_ocupados = len(
        session.exec(select(Quarto).where(Quarto.status == "ocupado")).all()
    )
    quartos_manutencao = len(
        session.exec(select(Quarto).where(Quarto.status == "manutencao")).all()
    )
    reservas_ativas = session.exec(
        select(Reserva).where(Reserva.status == "ativa")
    ).all()
    ocorrencias_abertas = session.exec(
        select(Ocorrencia).where(Ocorrencia.status == "aberta")
    ).all()
    quartos = session.exec(
        select(Quarto).order_by(Quarto.bloco, Quarto.numero)
    ).all()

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
            "quartos": quartos,
        },
    )


@app.get("/quartos", response_class=HTMLResponse)
async def listar_quartos(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    quartos = session.exec(
        select(Quarto).order_by(Quarto.bloco, Quarto.numero)
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="quartos.html",
        context={"usuario": usuario, "quartos": quartos},
    )


@app.post("/quartos/cadastrar")
async def cadastrar_quarto(
    request: Request,
    session: SessionDep,
    numero: str = Form(...),
    bloco: str = Form(...),
    capacidade: int = Form(default=1, ge=1),
    tipo: str = Form(default="compartilhado"),
    status: str = Form(default="livre"),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    quarto = Quarto(
        numero=numero.strip(),
        bloco=bloco.strip(),
        capacidade=capacidade,
        tipo=tipo,
        status=status,
    )
    session.add(quarto)
    session.commit()
    return RedirectResponse(url="/quartos", status_code=303)
