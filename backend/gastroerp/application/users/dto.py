import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CreateUserInput:
    nombre: str
    email: str
    password: str
    role_id: uuid.UUID
    location_ids: list[uuid.UUID]


@dataclass(frozen=True)
class UpdateUserInput:
    nombre: str | None = None
    role_id: uuid.UUID | None = None
    location_ids: list[uuid.UUID] | None = None
