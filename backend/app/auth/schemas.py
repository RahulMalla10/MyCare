from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    email: EmailStr = Field(max_length=128)
    password: str = Field(min_length=12, max_length=128)
    confirmation: str = Field(min_length=12, max_length=128)


class LoginRequest(StrictModel):
    email: EmailStr = Field(max_length=128)
    password: str = Field(min_length=1, max_length=128)


class AuthUser(BaseModel):
    id: int
    email: str


class AuthResponse(BaseModel):
    user: AuthUser
