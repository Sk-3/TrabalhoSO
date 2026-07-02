"""
Subpacote ``nucleo``: motor da simulação.

Componentes:
- ``Simulador``: orquestra o loop por tick.
- ``Despachante``: atribui tarefas prontas aos processadores
  consultando o ``Escalonador``.
- ``Historico``: lista de snapshots para avançar/retroceder.
"""

from .simulador import Simulador
from .despachante import Despachante
from .historico import Historico

__all__ = ["Simulador", "Despachante", "Historico"]
