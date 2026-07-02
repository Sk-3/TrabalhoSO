"""
Módulo ``srtf``: Shortest Remaining Time First.

Implementa o algoritmo SRTF descrito por Maziero na seção 6.4.4 do
livro. É a versão preemptiva do SJF: a cada decisão (chegada de nova
tarefa ou tick), reavalia-se quem tem o **menor tempo restante**.

A validação canônica é a Figura 6.5 do livro, que parte da Tabela 6.1.
"""

from __future__ import annotations

from typing import Optional

from ..modelo.tcb import TCB
from .base import Escalonador
from .registro import registrar_escalonador


@registrar_escalonador("SRTF")
class EscalonadorSRTF(Escalonador):
    """
    Escalonador Shortest Remaining Time First (preemptivo).

    Critério primário: menor ``tempo_restante``.
    Em empate, aplica os critérios universais do requisito 4.3.
    """

    def selecionar_proxima(
        self,
        prontas: list[TCB],
        em_execucao: Optional[TCB],
        tick_atual: int,
    ) -> tuple[TCB, bool]:
        """
        Escolhe a próxima tarefa.

        Inclui ``em_execucao`` na competição (se ainda não terminou) —
        essa é a essência do "preemptivo": a tarefa em execução só
        permanece se ainda for a mais curta. Sem isso o SRTF degenera
        em SJF não-preemptivo.
        """
        candidatos = list(prontas)
        if (
            em_execucao is not None
            and not em_execucao.terminou()
            and em_execucao not in candidatos
        ):
            candidatos.append(em_execucao)

        if not candidatos:
            raise ValueError("Nenhuma tarefa disponível para SRTF.")

        _, com_menor_restante = self._argmin(candidatos, lambda t: t.tempo_restante)
        return self._aplicar_desempate(com_menor_restante, em_execucao)
