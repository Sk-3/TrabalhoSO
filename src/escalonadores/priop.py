"""
Módulo ``priop``: Prioridade Preemptivo (PRIOp).

Implementa o algoritmo descrito por Maziero na seção 6.4.5. Atenção à
**escala positiva**: maior número = mais prioritário (Tabela 6.1 e
Figura 6.7 do livro). Esta convenção precisa ficar explícita no código
e no README, pois muitos textos usam a convenção oposta.
"""

from __future__ import annotations

from typing import Optional

from ..modelo.tcb import TCB
from .base import Escalonador
from .registro import registrar_escalonador


@registrar_escalonador("PRIOP")
class EscalonadorPRIOp(Escalonador):
    """
    Escalonador por prioridade estática, preemptivo.

    Critério primário: maior prioridade estática (escala positiva).
    Em empate, aplica os critérios universais do requisito 4.3.

    Por que escala positiva? Porque é a convenção do livro adotado
    como referência (Maziero, Tabela 6.1). Mantemos essa escolha em
    todo o sistema e a documentamos no README.
    """

    def selecionar_proxima(
        self,
        prontas: list[TCB],
        em_execucao: Optional[TCB],
        tick_atual: int,
    ) -> tuple[TCB, bool]:
        """
        Escolhe a tarefa de **maior prioridade estática**.

        Inclui ``em_execucao`` na competição (se não terminou) — é o
        que torna o algoritmo preemptivo: a tarefa só permanece na CPU
        se continuar sendo a mais prioritária.
        """
        candidatos = list(prontas)
        if (
            em_execucao is not None
            and not em_execucao.terminou()
            and em_execucao not in candidatos
        ):
            candidatos.append(em_execucao)

        if not candidatos:
            raise ValueError("Nenhuma tarefa disponível para PRIOp.")

        # Maior prioridade => menor (-prioridade). Reaproveitamos
        # ``_argmin`` invertendo o sinal.
        _, com_maior_prio = self._argmin(
            candidatos, lambda t: -t.prioridade_estatica
        )
        return self._aplicar_desempate(com_maior_prio, em_execucao)
