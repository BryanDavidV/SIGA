from contextlib import asynccontextmanager
from datetime import date
import hashlib

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from database import SessionDep, criar_banco_tabelas, engine
from models import (
    Usuario,
    Administrador,
    Estudante,
    Quarto,
    Reserva,
    Ocorrencia,
)

NOME_ADMIN_PADRAO = "admin_default"
EMAIL_ADMIN_PADRAO = "admin@email.local"
SENHA_ADMIN_PADRAO = "admin123"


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
            select(Usuario).where(Usuario.email == EMAIL_ADMIN_PADRAO)).first()
        if not admin_existente:
            admin_user = Usuario(
                nome=NOME_ADMIN_PADRAO,
                email=EMAIL_ADMIN_PADRAO,
                senha=hash_senha(SENHA_ADMIN_PADRAO),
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


app = FastAPI(title="SIGA - Sistema Integrado de Gerenciamento do Alojamento", lifespan=lifespan)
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
        select(Usuario).where(Usuario.email == email.strip())).first()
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
    quartos_livres = len(session.exec(select(Quarto).where(Quarto.status == "livre")).all())
    quartos_ocupados = len(session.exec(select(Quarto).where(Quarto.status == "ocupado")).all())
    quartos_manutencao = len(session.exec(select(Quarto).where(Quarto.status == "manutencao")).all())

    reservas_ativas = session.exec(
        select(Reserva).where(Reserva.status == "ativa")).all()
    ocorrencias_abertas = session.exec(
        select(Ocorrencia).where(Ocorrencia.status == "aberta")).all()
    quartos = session.exec(select(Quarto).order_by(Quarto.sala, Quarto.numero)).all()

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
        },)


@app.get("/quartos", response_class=HTMLResponse)
async def listar_quartos(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    quartos = session.exec(select(Quarto).order_by(Quarto.sala, Quarto.numero)).all()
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
    sala: str = Form(...),
    capacidade: int = Form(default=1, ge=1),
    tipo: str = Form(default="compartilhado"),
    status: str = Form(default="livre"),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    quarto = Quarto(
        numero=numero.strip(),
        sala=sala.strip(),
        capacidade=capacidade,
        tipo=tipo,
        status=status,
    )
    session.add(quarto)
    session.commit()
    return RedirectResponse(url="/quartos", status_code=303)


@app.get("/quartos/editar/{quarto_id}", response_class=HTMLResponse)
async def editar_quarto_form(request: Request, quarto_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        return RedirectResponse(url="/login", status_code=303)
    quarto = session.get(Quarto, quarto_id)
    if not quarto:
        raise HTTPException(status_code=404, detail="Quarto não encontrado.")
    return templates.TemplateResponse(
        request=request,
        name="editar_quarto.html",
        context={"usuario": usuario, "quarto": quarto},
    )


@app.post("/quartos/editar/{quarto_id}")
async def editar_quarto(
    request: Request,
    quarto_id: int,
    session: SessionDep,
    numero: str = Form(...),
    sala: str = Form(...),
    capacidade: int = Form(..., ge=1),
    tipo: str = Form(...),
    status: str = Form(...),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    quarto = session.get(Quarto, quarto_id)
    if not quarto:
        raise HTTPException(status_code=404, detail="Quarto não encontrado.")
    quarto.numero = numero.strip()
    quarto.sala = sala.strip()
    quarto.capacidade = capacidade
    quarto.tipo = tipo
    quarto.status = status
    session.commit()
    return RedirectResponse(url="/quartos", status_code=303)


@app.get("/quartos/excluir/{quarto_id}")
async def excluir_quarto(request: Request, quarto_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    quarto = session.get(Quarto, quarto_id)
    if quarto:
        session.delete(quarto)
        session.commit()
    return RedirectResponse(url="/quartos", status_code=303)


@app.get("/estudantes", response_class=HTMLResponse)
async def listar_estudantes(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    estudantes = session.exec(select(Estudante)).all()
    return templates.TemplateResponse(
        request=request,
        name="estudantes.html",
        context={"usuario": usuario, "estudantes": estudantes},
    )


@app.post("/estudantes/cadastrar")
async def cadastrar_estudante(
    request: Request,
    session: SessionDep,
    nome: str = Form(...),
    email: str = Form(...),
    senha: str = Form(...),
    matricula: str = Form(...),
    curso: str = Form(...),
    turma: str = Form(...),
    telefone: str = Form(""),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    if session.exec(select(Usuario).where(Usuario.email == email.strip())).first():
        raise HTTPException(status_code=422, detail="E-mail já cadastrado.")
    if session.exec(select(Estudante).where(Estudante.matricula == matricula.strip())).first():
        raise HTTPException(status_code=422, detail="Matrícula já cadastrada.")

    novo_usuario = Usuario(
        nome=nome.strip(),
        email=email.strip(),
        senha=hash_senha(senha),
        tipo="estudante",
        status="ativo",
    )
    session.add(novo_usuario)
    session.commit()
    session.refresh(novo_usuario)

    estudante = Estudante(
        matricula=matricula.strip(),
        curso=curso.strip(),
        turma=turma.strip(),
        telefone=telefone.strip(),
        id_usuario=novo_usuario.id,
    )
    session.add(estudante)
    session.commit()
    return RedirectResponse(url="/estudantes", status_code=303)


@app.get("/estudantes/editar/{estudante_id}", response_class=HTMLResponse)
async def editar_estudante_form(request: Request, estudante_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        return RedirectResponse(url="/login", status_code=303)
    estudante = session.get(Estudante, estudante_id)
    if not estudante:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    return templates.TemplateResponse(
        request=request,
        name="editar_estudante.html",
        context={"usuario": usuario, "estudante": estudante},
    )


@app.post("/estudantes/editar/{estudante_id}")
async def editar_estudante(
    request: Request,
    estudante_id: int,
    session: SessionDep,
    nome: str = Form(...),
    email: str = Form(...),
    matricula: str = Form(...),
    curso: str = Form(...),
    turma: str = Form(...),
    telefone: str = Form(""),
    status: str = Form("ativo"),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    estudante = session.get(Estudante, estudante_id)
    if not estudante:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    user = session.get(Usuario, estudante.id_usuario)
    if user:
        user.nome = nome.strip()
        user.email = email.strip()
        user.status = status
    estudante.matricula = matricula.strip()
    estudante.curso = curso.strip()
    estudante.turma = turma.strip()
    estudante.telefone = telefone.strip()
    session.commit()
    return RedirectResponse(url="/estudantes", status_code=303)


@app.get("/estudantes/excluir/{estudante_id}")
async def excluir_estudante(request: Request, estudante_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    estudante = session.get(Estudante, estudante_id)
    if estudante:
        user = session.get(Usuario, estudante.id_usuario)
        session.delete(estudante)
        if user:
            session.delete(user)
        session.commit()
    return RedirectResponse(url="/estudantes", status_code=303)


@app.get("/admins", response_class=HTMLResponse)
async def listar_admins(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    if usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    admins = session.exec(
        select(Usuario).where(Usuario.tipo == "admin").order_by(Usuario.nome)).all()
    return templates.TemplateResponse(
        request=request,
        name="admins.html",
        context={
            "usuario": usuario,
            "admins": admins,
            "email_admin_padrao": EMAIL_ADMIN_PADRAO,
        },)


@app.post("/admins/cadastrar")
async def cadastrar_admin(
    request: Request,
    session: SessionDep,
    nome: str = Form(...),
    email: str = Form(...),
    senha: str = Form(...),
    cargo: str = Form("Administrador"),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    if session.exec(select(Usuario).where(Usuario.email == email.strip())).first():
        raise HTTPException(status_code=422, detail="E-mail já cadastrado.")

    novo_usuario = Usuario(
        nome=nome.strip(),
        email=email.strip(),
        senha=hash_senha(senha),
        tipo="admin",
        status="ativo",
    )
    session.add(novo_usuario)
    session.commit()
    session.refresh(novo_usuario)

    perfil = Administrador(
        cargo=cargo.strip() or "Administrador",
        id_usuario=novo_usuario.id,
    )
    session.add(perfil)
    session.commit()
    return RedirectResponse(url="/admins", status_code=303)


@app.get("/usuarios/editar/{usuario_id}", response_class=HTMLResponse)
async def editar_usuario_form(request: Request, usuario_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        return RedirectResponse(url="/login", status_code=303)
    alvo = session.get(Usuario, usuario_id)
    if not alvo or alvo.tipo != "admin":
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    return templates.TemplateResponse(
        request=request,
        name="editar_usuario.html",
        context={
            "usuario": usuario,
            "alvo": alvo,
            "email_admin_padrao": EMAIL_ADMIN_PADRAO,
        },)


@app.post("/usuarios/editar/{usuario_id}")
async def editar_usuario(
    request: Request,
    usuario_id: int,
    session: SessionDep,
    nome: str = Form(...),
    email: str = Form(...),
    cargo: str = Form("Administrador"),
    status: str = Form("ativo"),
    nova_senha: str = Form(""),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    alvo = session.get(Usuario, usuario_id)
    if not alvo or alvo.tipo != "admin":
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    if alvo.email == EMAIL_ADMIN_PADRAO:
        email = EMAIL_ADMIN_PADRAO
        status = "ativo"
    if alvo.id == usuario.id and status != "ativo":
        raise HTTPException(status_code=422, detail="Você não pode inativar o próprio usuário.")
    email_em_uso = session.exec(
        select(Usuario).where(Usuario.email == email.strip(), Usuario.id != alvo.id)).first()
    if email_em_uso:
        raise HTTPException(status_code=422, detail="E-mail já cadastrado.")
    alvo.nome = nome.strip()
    alvo.email = email.strip()
    alvo.status = status
    if nova_senha.strip():
        alvo.senha = hash_senha(nova_senha)
    if alvo.administrador:
        alvo.administrador.cargo = cargo.strip() or "Administrador"
    session.commit()
    return RedirectResponse(url="/admins", status_code=303)


@app.get("/reservas", response_class=HTMLResponse)
async def listar_reservas(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    reservas = session.exec(select(Reserva).order_by(Reserva.data_inicio.desc())).all()
    estudantes = session.exec(select(Estudante)).all()
    quartos = session.exec(select(Quarto).where(Quarto.status != "manutencao")).all()
    return templates.TemplateResponse(
        request=request,
        name="reservas.html",
        context={
            "usuario": usuario,
            "reservas": reservas,
            "estudantes": estudantes,
            "quartos": quartos,
            "data_hoje": date.today().isoformat(),
        },)


@app.post("/reservas/cadastrar")
async def cadastrar_reserva(
    request: Request,
    session: SessionDep,
    id_estudante: int = Form(...),
    id_quarto: int = Form(...),
    data_inicio: date = Form(...),
    data_fim: date | None = Form(None),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    quarto = session.get(Quarto, id_quarto)
    if not quarto:
        raise HTTPException(status_code=404, detail="Quarto não encontrado.")
    if quarto.status == "manutencao":
        raise HTTPException(status_code=422, detail="Quarto em manutenção.")
    reserva = Reserva(
        data_inicio=data_inicio,
        data_fim=data_fim,
        status="ativa",
        id_estudante=id_estudante,
        id_quarto=id_quarto,
    )
    session.add(reserva)
    quarto.status = "ocupado"
    session.commit()
    return RedirectResponse(url="/reservas", status_code=303)


@app.get("/reservas/finalizar/{reserva_id}")
async def finalizar_reserva(request: Request, reserva_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    reserva = session.get(Reserva, reserva_id)
    if reserva and reserva.status == "ativa":
        reserva.status = "finalizada"
        reserva.data_fim = date.today()
        quarto = session.get(Quarto, reserva.id_quarto)
        if quarto:
            outras = session.exec(
                select(Reserva).where(
                    Reserva.id_quarto == quarto.id,
                    Reserva.status == "ativa",
                    Reserva.id != reserva.id,
                )).all()
            if not outras:
                quarto.status = "livre"
        session.commit()
    return RedirectResponse(url="/reservas", status_code=303)


@app.get("/reservas/cancelar/{reserva_id}")
async def cancelar_reserva(request: Request, reserva_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    reserva = session.get(Reserva, reserva_id)
    if reserva and reserva.status == "ativa":
        reserva.status = "cancelada"
        quarto = session.get(Quarto, reserva.id_quarto)
        if quarto:
            outras = session.exec(
                select(Reserva).where(
                    Reserva.id_quarto == quarto.id,
                    Reserva.status == "ativa",
                    Reserva.id != reserva.id,
                )).all()
            if not outras:
                quarto.status = "livre"
        session.commit()
    return RedirectResponse(url="/reservas", status_code=303)


@app.get("/ocorrencias", response_class=HTMLResponse)
async def listar_ocorrencias(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    ocorrencias = session.exec(
        select(Ocorrencia).order_by(Ocorrencia.data.desc())).all()
    quartos = session.exec(select(Quarto)).all()
    return templates.TemplateResponse(
        request=request,
        name="ocorrencias.html",
        context={
            "usuario": usuario,
            "ocorrencias": ocorrencias,
            "quartos": quartos,
            "data_hoje": date.today().isoformat(),
        },)


@app.post("/ocorrencias/cadastrar")
async def cadastrar_ocorrencia(
    request: Request,
    session: SessionDep,
    descricao: str = Form(...),
    tipo: str = Form(default="manutencao"),
    id_quarto: int | None = Form(None),
    data: date = Form(...),
):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        raise HTTPException(status_code=403, detail="Acesso negado.")
    ocorrencia = Ocorrencia(
        descricao=descricao.strip(),
        data=data,
        tipo=tipo,
        status="aberta",
        id_usuario=usuario.id,
        id_quarto=id_quarto if id_quarto else None,
    )
    session.add(ocorrencia)
    if id_quarto:
        quarto = session.get(Quarto, id_quarto)
        if quarto and tipo == "manutencao":
            quarto.status = "manutencao"
    session.commit()
    return RedirectResponse(url="/ocorrencias", status_code=303)


@app.get("/ocorrencias/resolver/{ocorrencia_id}")
async def resolver_ocorrencia(request: Request, ocorrencia_id: int, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario or usuario.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado.")
    ocorrencia = session.get(Ocorrencia, ocorrencia_id)
    if ocorrencia and ocorrencia.status == "aberta":
        ocorrencia.status = "resolvida"
        if ocorrencia.id_quarto and ocorrencia.tipo == "manutencao":
            outras = session.exec(
                select(Ocorrencia).where(
                    Ocorrencia.id_quarto == ocorrencia.id_quarto,
                    Ocorrencia.status == "aberta",
                    Ocorrencia.tipo == "manutencao",
                    Ocorrencia.id != ocorrencia.id,
                )).all()
            if not outras:
                quarto = session.get(Quarto, ocorrencia.id_quarto)
                if quarto and quarto.status == "manutencao":
                    reservas_ativas = session.exec(
                        select(Reserva).where(
                            Reserva.id_quarto == quarto.id,
                            Reserva.status == "ativa",
                        )).all()
                    if not reservas_ativas:
                        quarto.status = "livre"
        session.commit()
    return RedirectResponse(url="/ocorrencias", status_code=303)


@app.get("/historico", response_class=HTMLResponse)
async def historico(request: Request, session: SessionDep):
    usuario = obter_usuario_logado(request, session)
    if not usuario:
        return RedirectResponse(url="/login", status_code=303)
    reservas = session.exec(select(Reserva).order_by(Reserva.data_inicio.desc())).all()
    ocorrencias = session.exec(
        select(Ocorrencia).order_by(Ocorrencia.data.desc())).all()
    return templates.TemplateResponse(
        request=request,
        name="historico.html",
        context={
            "usuario": usuario,
            "reservas": reservas,
            "ocorrencias": ocorrencias,
        },)
