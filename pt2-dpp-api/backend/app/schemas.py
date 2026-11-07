"""Modelos de entrada y salida (Pydantic). Copian components/schemas de api/openapi.yaml.

Las entradas usan extra="forbid" (= additionalProperties: false): un campo que no está en el
contrato da 422. Así nadie puede colar, por ejemplo, "accountType": "ADMIN" en el registro.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Validación sencilla del email (sin dependencias extra): algo@algo.tld, sin espacios.
Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=254,
    pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
# El contrato acepta mayúsculas; se guarda en minúsculas (la BD lo exige).
EthAddress = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{40}$", to_lower=True)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(_Input):
    email: Email
    password: str = Field(min_length=10, max_length=128)
    displayName: DisplayName
    walletAddress: EthAddress | None = None


class LoginRequest(_Input):
    email: Email
    password: str = Field(max_length=128)


class RefreshRequest(_Input):
    refreshToken: str = Field(max_length=200)


class UpdateMeRequest(_Input):
    # Campos opcionales pero NO anulables (como en el contrato): omitirlos no cambia nada,
    # enviar null da 422. Pydantic no valida el valor por defecto, solo lo que llega.
    displayName: DisplayName = None
    walletAddress: EthAddress = None


class TokenPair(BaseModel):
    accessToken: str
    refreshToken: str
    expiresIn: int
    tokenType: Literal["Bearer"] = "Bearer"


class User(BaseModel):
    userId: str
    email: str
    displayName: str
    accountType: Literal["CITIZEN", "ENTITY", "ADMIN"]
    roles: list[str]
    entityId: str | None = None
    walletAddress: str | None = None
    tokenBalance: str | None = None  # lo rellenará la integración con PT5
