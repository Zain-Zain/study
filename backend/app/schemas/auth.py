from pydantic import BaseModel, Field, field_validator


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def _norm(cls, v: str) -> str:
        return v.strip().lower()


class SignupIn(LoginIn):
    password: str = Field(min_length=10, max_length=128)
    code: str = ""

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v:
            raise ValueError("Enter a valid email address.")
        return v


class UserOut(BaseModel):
    id: int
    email: str | None


class MeOut(UserOut):
    auth_mode: str
