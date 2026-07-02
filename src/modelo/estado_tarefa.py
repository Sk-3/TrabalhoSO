"""
Módulo ``estado_tarefa``: define a enumeração ``EstadoTarefa``.

Modela os estados possíveis de uma tarefa conforme descrito por Maziero
no Capítulo 4 (Conceito de tarefa), seção 4.4 e Figura 4.7. Embora o
Projeto A só transite entre NOVA → PRONTA → EXECUTANDO → TERMINADA, o
estado SUSPENSA já é declarado aqui para que o Projeto B (que tratará
suspensões por E/S e mutex) possa reaproveitar todo o restante do código
sem alterações estruturais.
"""

from __future__ import annotations

from enum import Enum


class EstadoTarefa(Enum):
    """
    Estados possíveis de uma tarefa no ciclo de vida.

    Os valores são strings legíveis para facilitar a depuração e o
    rendering direto na interface gráfica (tabela de TCBs).

    Transições válidas (Maziero, Fig. 4.7):
      NOVA       -> PRONTA          (admissão pelo escalonador)
      PRONTA     -> EXECUTANDO      (despacho)
      EXECUTANDO -> PRONTA          (preempção: fim de quantum/preempção
                                     por SRTF/PRIOp)
      EXECUTANDO -> SUSPENSA        (E/S, mutex — Projeto B)
      SUSPENSA   -> PRONTA          (recurso liberado — Projeto B)
      EXECUTANDO -> TERMINADA       (tempo restante zero)
    """

    NOVA = "NOVA"
    PRONTA = "PRONTA"
    EXECUTANDO = "EXECUTANDO"
    SUSPENSA = "SUSPENSA"
    TERMINADA = "TERMINADA"

    def __str__(self) -> str:
        """Representação curta para tabelas e logs."""
        return self.value
