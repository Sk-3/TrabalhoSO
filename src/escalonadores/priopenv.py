"""
Módulo ``priopenv``: Prioridade Preemptivo com Envelhecimento (PRIOPEnv).

Implementa o requisito B-1: o algoritmo PRIOd da seção 6.4.6 do livro
do Maziero, validado contra a Figura 6.8. Cada tarefa tem uma
prioridade **estática** (fixa, do arquivo) e uma **dinâmica**, que
evolui:

    Ao ingressar:   pd ← pe
    Em cada ativação do escalonador:
        escolhida:  pd ← pe            (a tarefa "rejuvenesce")
        preteridas: pd ← pd + alpha    (as demais "envelhecem")

O ponto sutil — e a razão do atributo ``reavalia_somente_em_ativacao``
— está na nota da Figura 6.8: *"as prioridades das tarefas só são
reavaliadas quando uma tarefa inicia ou encerra"*. Entre ativações, a
tarefa em execução continua na CPU mesmo que alguém na fila tenha
prioridade dinâmica maior. As ativações são: chegada de tarefa,
término, suspensão (E/S/mutex), despertar e quantum expirado (o
quantum do cabeçalho — req. B-1.1 — é o gatilho de preempção por
tempo).

O envelhecimento elimina a inanição do PRIOp puro: tarefas de baixa
prioridade acumulam +alpha por ativação até inevitavelmente vencerem.
"""

from __future__ import annotations

from typing import Optional

from ..modelo.tcb import TCB
from .base import Escalonador
from .registro import registrar_escalonador


@registrar_escalonador("PRIOPENV")
class EscalonadorPRIOPEnv(Escalonador):
    """
    Escalonador por prioridade dinâmica com envelhecimento (preemptivo).

    Critério primário: maior ``prioridade_dinamica`` (escala positiva,
    como no PRIOp). Desempate na ordem exigida pelo req. B-1.3:

        1. Maior prioridade **estática**;
        2. Tarefa que já estava executando (evita troca de contexto
           para a própria tarefa);
        3. Menor instante de ingresso;
        4. Menor duração total;
        5. Sorteio (com ★ no Gantt).

    Os critérios 2–5 são exatamente a cadeia universal do Projeto A
    (``_aplicar_desempate``), então a reutilizamos após aplicar o
    critério 1.
    """

    reavalia_somente_em_ativacao = True
    preempta_por_quantum = True

    def selecionar_proxima(
        self,
        prontas: list[TCB],
        em_execucao: Optional[TCB],
        tick_atual: int,
    ) -> tuple[TCB, bool]:
        """
        Escolhe a tarefa de maior prioridade dinâmica.

        ``em_execucao`` entra na competição (se não terminou) — a
        preempção acontece quando alguém a supera na ativação.
        """
        candidatos = list(prontas)
        if (
            em_execucao is not None
            and not em_execucao.terminou()
            and em_execucao not in candidatos
        ):
            candidatos.append(em_execucao)

        if not candidatos:
            raise ValueError("Nenhuma tarefa disponível para PRIOPEnv.")

        # Critério primário: maior prioridade dinâmica.
        _, com_maior_pd = self._argmin(
            candidatos, lambda t: -t.prioridade_dinamica
        )
        # Desempate 1 (req. B-1.3): maior prioridade estática.
        _, com_maior_pe = self._argmin(
            com_maior_pd, lambda t: -t.prioridade_estatica
        )
        # Desempates 2-5: cadeia universal (em execução, ingresso,
        # duração, sorteio).
        return self._aplicar_desempate(com_maior_pe, em_execucao)

    def reavaliar_apos_despacho(
        self,
        escolhidas: list[TCB],
        preteridas: list[TCB],
    ) -> None:
        """
        Aplica o envelhecimento de uma ativação (Maziero 6.4.6).

        As tarefas com CPU rejuvenescem (``pd ← pe``); as prontas
        preteridas envelhecem (``pd ← pd + alpha``). Em máquinas com
        várias CPUs, todas as escolhidas rejuvenescem — cada uma "foi
        escolhida" nesta ativação.
        """
        for t in escolhidas:
            t.prioridade_dinamica = t.prioridade_estatica
        for t in preteridas:
            t.prioridade_dinamica += self.alpha
