from dataclasses import dataclass


@dataclass(frozen=True)
class CreateUnitOfMeasureInput:
    nombre: str


@dataclass(frozen=True)
class UpdateUnitOfMeasureInput:
    nombre: str | None = None
