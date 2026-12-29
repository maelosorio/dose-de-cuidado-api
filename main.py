import os
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session, select

from auth import criar_token, get_usuario_atual
from database import criar_tabelas, get_session
from models import Dose, Medicamento, Usuario
from schemas import (
    DoseConfirmar,
    DosePublico,
    MedicamentoCriar,
    MedicamentoPublico,
    UsuarioCriar,
    UsuarioLogin,
    UsuarioPublico,
)

senha_hash = PasswordHash((BcryptHasher(),))


@asynccontextmanager
async def lifespan(app: FastAPI):
    criar_tabelas()
    yield


app = FastAPI(lifespan=lifespan)

# Libera o front-end (Vite) a chamar a API pelo navegador
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"mensagem": "Dose de Cuidado API rodando!"}


@app.post("/usuarios", response_model=UsuarioPublico, status_code=201)
def cadastrar_usuario(dados: UsuarioCriar, session: Session = Depends(get_session)):
    # Verifica se o e-mail já está cadastrado
    existente = session.exec(
        select(Usuario).where(Usuario.email == dados.email)
    ).first()
    if existente:
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")

    usuario = Usuario(
        nome=dados.nome,
        email=dados.email,
        senha=senha_hash.hash(dados.senha),
    )
    session.add(usuario)
    session.commit()
    session.refresh(usuario)
    return usuario


@app.post("/login")
def login(dados: UsuarioLogin, session: Session = Depends(get_session)):
    usuario = session.exec(
        select(Usuario).where(Usuario.email == dados.email)
    ).first()

    # Mesma mensagem para e-mail ou senha errados (não revela qual dos dois falhou)
    if not usuario or not senha_hash.verify(dados.senha, usuario.senha):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")

    return {
        "mensagem": "Login realizado com sucesso",
        "access_token": criar_token(usuario.id),
        "token_type": "bearer",
    }


@app.post("/medicamentos", response_model=MedicamentoPublico, status_code=201)
def cadastrar_medicamento(
    dados: MedicamentoCriar,
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    medicamento = Medicamento(
        usuario_id=usuario.id,
        nome=dados.nome,
        dosagem=dados.dosagem,
        horarios=dados.horarios,
        frequencia=dados.frequencia,
    )
    session.add(medicamento)
    session.commit()
    session.refresh(medicamento)
    return medicamento


@app.get("/medicamentos", response_model=list[MedicamentoPublico])
def listar_medicamentos(
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    # Só devolve os medicamentos do usuário logado
    return session.exec(
        select(Medicamento).where(Medicamento.usuario_id == usuario.id)
    ).all()


@app.put("/medicamentos/{medicamento_id}", response_model=MedicamentoPublico)
def editar_medicamento(
    medicamento_id: UUID,
    dados: MedicamentoCriar,
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    medicamento = session.get(Medicamento, medicamento_id)

    # Mesma resposta se não existe ou se é de outro usuário
    if not medicamento or medicamento.usuario_id != usuario.id:
        raise HTTPException(status_code=404, detail="Medicamento não encontrado")

    medicamento.nome = dados.nome
    medicamento.dosagem = dados.dosagem
    medicamento.horarios = dados.horarios
    medicamento.frequencia = dados.frequencia

    session.add(medicamento)
    session.commit()
    session.refresh(medicamento)
    return medicamento


@app.delete("/medicamentos/{medicamento_id}", status_code=204)
def excluir_medicamento(
    medicamento_id: UUID,
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    medicamento = session.get(Medicamento, medicamento_id)

    if not medicamento or medicamento.usuario_id != usuario.id:
        raise HTTPException(status_code=404, detail="Medicamento não encontrado")

    # Apaga primeiro as doses: o banco não deixa excluir um medicamento
    # enquanto existirem doses ligadas a ele
    doses = session.exec(
        select(Dose).where(Dose.medicamento_id == medicamento_id)
    ).all()
    for dose in doses:
        session.delete(dose)
    session.flush()

    session.delete(medicamento)
    session.commit()


@app.post(
    "/medicamentos/{medicamento_id}/doses",
    response_model=DosePublico,
    status_code=201,
)
def confirmar_dose(
    medicamento_id: UUID,
    dados: DoseConfirmar,
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    medicamento = session.get(Medicamento, medicamento_id)

    if not medicamento or medicamento.usuario_id != usuario.id:
        raise HTTPException(status_code=404, detail="Medicamento não encontrado")

    dose = Dose(
        medicamento_id=medicamento_id,
        data=dados.data,
        hora=dados.hora,
        status="concluido",
    )
    session.add(dose)
    session.commit()
    session.refresh(dose)
    return dose


@app.get("/historico", response_model=list[DosePublico])
def listar_historico(
    usuario: Usuario = Depends(get_usuario_atual),
    session: Session = Depends(get_session),
):
    # Pega só as doses cujos medicamentos são do usuário logado
    return session.exec(
        select(Dose)
        .join(Medicamento)
        .where(Medicamento.usuario_id == usuario.id)
    ).all()