from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import create_token, get_current_user, hash_password, verify_password
from bot import get_bot_reply
from database import Base, engine, get_db
from models import ChatSession, Message, User
from schemas import LoginIn, MessageIn, MessageOut, RegisterIn, SessionOut, TokenOut


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Чат-бот поддержки", lifespan=lifespan)
  
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/auth/register", response_model=TokenOut)
async def register(data: RegisterIn, db: AsyncSession = Depends(get_db)):
    exists = await db.scalar(select(User).where(User.email == data.email))
    if exists:
        raise HTTPException(400, "Пользователь уже существует")
    user = User(email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    await db.commit()
    return TokenOut(access_token=create_token(user.email))
 

@app.post("/auth/login", response_model=TokenOut)
async def login(data: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == data.email))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Неверный email или пароль")
    return TokenOut(access_token=create_token(user.email))


@app.post("/chat/session", response_model=SessionOut)
async def create_session(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    s = ChatSession(user_id=user.id)
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return SessionOut(id=s.id, created_at=s.created_at.isoformat())


@app.post("/chat/message", response_model=MessageOut)
async def send_message(
    data: MessageIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, data.session_id)
    if not session:
        raise HTTPException(404, "Сессия не найдена")
    if session.user_id != user.id:
        raise HTTPException(403, "Нет доступа к этой сессии")

    db.add(Message(session_id=session.id, sender="user", text=data.text))
    reply = get_bot_reply(data.text)
    bot_msg = Message(session_id=session.id, sender="bot", text=reply)
    db.add(bot_msg)
    await db.commit()
    await db.refresh(bot_msg)
    return bot_msg


@app.get("/chat/history/{session_id}", response_model=list[MessageOut])
async def history(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Сессия не найдена")
    if session.user_id != user.id:
        raise HTTPException(403, "Нет доступа к этой сессии")
    result = await db.scalars(
        select(Message).where(Message.session_id == session_id).order_by(Message.id)
    )
    return list(result)