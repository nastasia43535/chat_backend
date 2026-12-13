from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageIn(BaseModel):
    session_id: int
    text: str = Field(min_length=1, max_length=1000)


class MessageOut(BaseModel):
    id: int
    sender: str
    text: str

    model_config = {"from_attributes": True}


class SessionOut(BaseModel):
    id: int
    created_at: str