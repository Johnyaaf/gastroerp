from dataclasses import dataclass


@dataclass(frozen=True)
class CreateLocationInput:
    nombre: str
    direccion: str | None = None
    moneda: str = "CLP"
    zona_horaria: str = "America/Santiago"


@dataclass(frozen=True)
class UpdateLocationInput:
    nombre: str | None = None
    direccion: str | None = None
    moneda: str | None = None
    zona_horaria: str | None = None
