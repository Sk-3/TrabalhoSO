"""
Módulo ``base``: define a classe abstrata ``Escalonador``.

Todos os algoritmos derivam dela. A interface é proposital e
deliberadamente fina — só uma operação ``selecionar_proxima`` — para
forçar que toda decisão flua pelo mesmo ponto e que a lógica de
desempate seja reutilizada (requisito 4.3).
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from typing import Optional, Callable

from ..modelo.tcb import TCB


class Escalonador(ABC):
    """
    Interface comum a todos os escalonadores.

    Atributos de classe:
        nome: Identificador no arquivo de configuração (case-insensitive).
            Definido pelo decorator ``registrar_escalonador``; se você
            instanciar diretamente, o atributo virá da classe.
        reavalia_somente_em_ativacao: Se ``True`` (PRIOPEnv), o
            simulador só re-executa o despacho quando o escalonador é
            **ativado** — chegada, término, suspensão, despertar ou
            quantum expirado. É a semântica da nota da Figura 6.8 do
            Maziero: "as prioridades só são reavaliadas quando uma
            tarefa inicia ou encerra". Com ``False`` (SRTF/PRIOp), o
            despacho ocorre a cada tick, como no Projeto A.
        preempta_por_quantum: Se ``True``, esgotar o quantum na CPU
            conta como ativação e a tarefa perde a vantagem de "em
            execução" no desempate.
        alpha: Fator de envelhecimento (req. B-1.1). Só o PRIOPEnv o
            utiliza; fica na base para o ``Simulador`` poder configurar
            uniformemente a partir do arquivo.

    Os escalonadores são puros e sem estado entre chamadas — a única
    fonte de verdade é a lista de prontas. Isso facilita testes e
    permite trocar o algoritmo em tempo de execução (Projeto B).
    """

    nome: str = "ABSTRATO"
    reavalia_somente_em_ativacao: bool = False
    preempta_por_quantum: bool = False
    alpha: int = 1

    def __init__(self, gerador_aleatorio: Optional[random.Random] = None) -> None:
        """
        Args:
            gerador_aleatorio: PRNG usado nos sorteios de desempate. Por
                padrão usa um ``random.Random()`` independente do random
                global, para que testes possam fixar a semente sem
                afetar outros componentes.
        """
        self._random = gerador_aleatorio or random.Random()

    @abstractmethod
    def selecionar_proxima(
        self,
        prontas: list[TCB],
        em_execucao: Optional[TCB],
        tick_atual: int,
    ) -> tuple[TCB, bool]:
        """
        Retorna ``(tarefa_escolhida, houve_sorteio_desempate)``.

        Args:
            prontas: Lista (não vazia) de TCBs em estado PRONTA.
            em_execucao: TCB que estava executando neste processador no
                tick anterior (se houver) — usado pelo critério
                "tarefa em execução vence" para evitar troca
                desnecessária.
            tick_atual: Tick presente — repassado por completude (alguns
                algoritmos futuros podem precisar do tempo).
        """
        raise NotImplementedError

    def reavaliar_apos_despacho(
        self,
        escolhidas: list[TCB],
        preteridas: list[TCB],
    ) -> None:
        """
        Hook chamado pelo ``Simulador`` após cada **ativação** do
        escalonador (Projeto B).

        ``escolhidas`` são as tarefas que ficaram com CPU nesta
        ativação; ``preteridas`` são as prontas que não receberam CPU.
        A implementação padrão não faz nada — o PRIOPEnv sobrescreve
        para aplicar o envelhecimento (algoritmo da seção 6.4.6 do
        Maziero).
        """

    # ------------------------------------------------------------------
    # Critérios de desempate compartilhados (requisito 4.3)
    # ------------------------------------------------------------------
    def _aplicar_desempate(
        self,
        candidatas: list[TCB],
        em_execucao: Optional[TCB],
    ) -> tuple[TCB, bool]:
        """
        Aplica os critérios de desempate **na ordem exata** do
        requisito 4.3:

        1. Tarefa atualmente em execução vence (evita preempção
           desnecessária — Maziero seção 6.4 lembra que troca de
           contexto tem custo).
        2. Menor instante de ingresso.
        3. Menor duração total.
        4. Sorteio aleatório — emite o sinal ``houve_sorteio=True``
           para que o ``Simulador`` produza um ``EventoSorteio`` no
           Gantt.

        Recebe a lista já filtrada pelo critério primário do
        algoritmo (menor tempo restante, maior prioridade, etc.).

        Retorna ``(escolhida, houve_sorteio)``.
        """
        if not candidatas:
            raise ValueError("candidatas não pode ser vazia.")

        if len(candidatas) == 1:
            return candidatas[0], False

        # Critério 1 — tarefa em execução vence.
        if em_execucao is not None:
            for c in candidatas:
                if c.id == em_execucao.id:
                    return c, False

        # Critério 2 — menor instante de ingresso.
        menor_ingresso = min(c.instante_ingresso for c in candidatas)
        candidatas = [c for c in candidatas if c.instante_ingresso == menor_ingresso]
        if len(candidatas) == 1:
            return candidatas[0], False

        # Critério 3 — menor duração total.
        menor_duracao = min(c.duracao_total for c in candidatas)
        candidatas = [c for c in candidatas if c.duracao_total == menor_duracao]
        if len(candidatas) == 1:
            return candidatas[0], False

        # Critério 4 — sorteio aleatório.
        escolhida = self._random.choice(candidatas)
        return escolhida, True

    @staticmethod
    def _argmin(
        prontas: list[TCB], chave: Callable[[TCB], int]
    ) -> tuple[int, list[TCB]]:
        """
        Retorna ``(menor_valor, lista_dos_que_atingem_o_menor)``.

        Helper interno usado por SRTF para extrair o menor
        ``tempo_restante`` e por PRIOp (com sinal invertido) para a
        maior prioridade. Mantém a lógica de filtragem em um único lugar.
        """
        if not prontas:
            raise ValueError("prontas vazia.")
        menor = min(chave(t) for t in prontas)
        return menor, [t for t in prontas if chave(t) == menor]
