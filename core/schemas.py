from datetime import datetime
from typing import Literal, List
from pydantic import BaseModel, Field

StatusDispositivo = Literal["ONLINE", "OFFLINE", "FALSO_ONLINE", "RETENCAO_BAIXA", "DESATIVADA"]


class EventoTelemetria(BaseModel):
    servidor: str
    unidade: str
    grupo_raiz: str
    camera_id: str
    camera_nome: str
    status_anterior: StatusDispositivo | None
    status_atual: StatusDispositivo
    dias_gravados: float
    duracao_estado_minutos: int = 0
    tempo_formatado: str = "Agora"
    mudou_agora: bool = False
    timestamp: datetime = Field(default_factory=datetime.now)


class IncidenteDiagnostico(BaseModel):
    severidade: Literal["CRITICA", "ALTA", "MEDIA"]
    unidade: str
    causa_provavel: str = Field(description="Ex: Queda de link/NVR da unidade ou falha pontual PoE")
    dispositivos_afetados: List[str]
    acao_imediata: str


class BoletimEstruturado(BaseModel):
    resumo_executivo: str
    incidentes: List[IncidenteDiagnostico]
    recomendacao_preventiva: str