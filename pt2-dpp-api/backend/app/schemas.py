"""Modelos de entrada y salida (Pydantic). Copian components/schemas de api/openapi.yaml.

Las entradas usan extra="forbid" (= additionalProperties: false): un campo que no está en el
contrato da 422. Así nadie puede colar, por ejemplo, "accountType": "ADMIN" en el registro.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StringConstraints,
                      model_validator)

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
    tokenBalance: str | None = None  # saldo ECO leído de la blockchain (app/blockchain.py); null sin red


# --- Entidades --------------------------------------------------------------------------------

def _no_duplicates(roles: list[str]) -> list[str]:
    if len(set(roles)) != len(roles):
        raise ValueError("roles repetidos")
    return roles


EntityRole = Literal["MANUFACTURER", "LOGISTICS", "RETAILER", "RECYCLING_POINT"]
EntityRoles = Annotated[list[EntityRole], Field(min_length=1), AfterValidator(_no_duplicates)]
EntityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Una coordenada de secp256k1 son 32 bytes: 43 caracteres en base64url sin relleno
JwkCoordinate = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


class PublicJwk(_Input):
    # extra="forbid": un JWK con la parte privada ("d") da 422 y ni siquiera llega a la BD
    kty: Literal["EC"]
    crv: Literal["secp256k1"]
    x: JwkCoordinate
    y: JwkCoordinate


class EntityCreate(_Input):
    name: EntityName
    roles: EntityRoles
    publicKeyJwk: PublicJwk
    registeredId: str = Field(default=None, max_length=32)
    location: str = Field(default=None, max_length=200)


class EntityUpdate(_Input):
    # Como UpdateMeRequest: opcionales pero no anulables (null → 422). El DID, la clave, la
    # dirección y el NIF no están: extra="forbid" los rechaza con 422.
    name: EntityName = None
    roles: EntityRoles = None
    location: str = Field(default=None, max_length=200)
    active: StrictBool = None  # "false" o 0 dan 422 (el contrato pide boolean)

    @model_validator(mode="after")
    def _at_least_one(self):  # minProperties: 1
        if not self.model_fields_set:
            raise ValueError("hay que enviar al menos un campo")
        return self


class Entity(BaseModel):
    entityId: str
    name: str
    roles: list[str]
    registeredId: str | None = None
    did: str
    ethAddress: str
    location: str | None = None
    active: bool
    createdAt: datetime


# --- DPP --------------------------------------------------------------------------------------

LifecycleStatus = Literal["MANUFACTURED", "IN_TRANSIT", "IN_STORE", "SOLD", "REUSED", "RECYCLED"]


class DPPRecord(BaseModel):
    dppId: str
    productId: str
    version: int
    credential: str
    credentialDigest: str
    decoded: dict
    status: LifecycleStatus
    anchorTxHash: str | None = None
    createdAt: datetime
    updatedAt: datetime


class LifecycleEvent(BaseModel):
    eventId: str
    dppId: str
    type: Literal["SHIPPED", "RECEIVED", "SOLD", "REUSED", "RECYCLED"]
    actorEntityId: str
    issuerDid: str
    previousStatus: LifecycleStatus
    newStatus: LifecycleStatus
    credential: str
    credentialDigest: str
    epcisEvent: dict
    recordedAt: datetime
    txHash: str | None = None


class DPPList(BaseModel):
    items: list[DPPRecord]
    nextCursor: str | None = None


class DPPVersionSummary(BaseModel):
    version: int
    credentialDigest: str
    validFrom: datetime
    createdAt: datetime
    supersededAt: datetime | None = None
    anchorTxHash: str | None = None


class VerificationChecks(BaseModel):
    headerValid: bool
    didResolved: bool
    signatureValid: bool
    schemaValid: bool
    issuerIsManufacturer: bool
    massFractionsSumToOne: bool
    withinValidity: bool
    manufacturerActive: bool
    notRevoked: bool | None = None  # null mientras no se implemente Bitstring Status List
    onChainAnchorMatches: bool | None = None  # null mientras no esté anclado (PT5)


class VerificationResult(BaseModel):
    dppId: str
    valid: bool
    checks: VerificationChecks
    errors: list[str] = []


# --- Reciclaje -----------------------------------------------------------------------------------

# Una URI sin espacios ni caracteres de control (PostgreSQL no admite NUL en text)
_URI = r"^[A-Za-z][A-Za-z0-9+.-]*:[^\x00-\x20\x7f]+$"


class RecyclingSessionCreate(_Input):
    pointId: UUID


class RecyclingSession(BaseModel):
    sessionId: str
    pointId: str
    expiresAt: datetime


class MLClassification(_Input):
    materialCategory: Literal["plastic", "glass", "cardboard", "metal", "battery", "clothes"]
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    modelVersion: str = Field(max_length=50, pattern=r"^[^\x00]*$")


class DepositCreate(_Input):
    productId: str = Field(max_length=300, pattern=_URI)
    classification: MLClassification
    imageRef: str = Field(default=None, max_length=300, pattern=r"^[^\x00]*$")


class Reward(BaseModel):
    status: Literal["PENDING", "CONFIRMED", "FAILED"]
    amount: str
    txHash: str | None = None


class Deposit(BaseModel):
    depositId: str
    productId: str
    dppId: str | None = None
    citizenId: str
    pointId: str
    result: Literal["ACCEPTED", "REJECTED"]
    reasons: list[str]
    classification: MLClassification
    reward: Reward | None = None
    createdAt: datetime


class DepositList(BaseModel):
    items: list[Deposit]
    nextCursor: str | None = None
