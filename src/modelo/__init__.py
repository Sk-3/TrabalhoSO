"""
Subpacote modelo: contém as entidades de domínio do simulador.

Entidades centrais:
- ``EstadoTarefa``: enumeração dos estados possíveis de uma tarefa
  (Maziero, Figura 4.7).
- ``TCB``: Task Control Block, agregando todos os atributos de uma tarefa
  (Maziero, Capítulo 5.1).
- ``Processador``: representa uma CPU.
- ``RelogioGlobal``: relógio por ticks discretos.
- ``Evento`` (e subclasses): registros do log gráfico/simbólico.
- ``Snapshot``: foto imutável do estado do sistema em um tick.
"""

from .estado_tarefa import EstadoTarefa
from .tcb import TCB
from .processador import Processador
from .relogio import RelogioGlobal
from .evento import (
    Evento,
    EventoChegada,
    EventoTermino,
    EventoTrocaContexto,
    EventoSorteio,
    EventoProcessadorDesligado,
)
from .snapshot import Snapshot

__all__ = [
    "EstadoTarefa",
    "TCB",
    "Processador",
    "RelogioGlobal",
    "Evento",
    "EventoChegada",
    "EventoTermino",
    "EventoTrocaContexto",
    "EventoSorteio",
    "EventoProcessadorDesligado",
    "Snapshot",
]
