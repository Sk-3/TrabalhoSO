"""
Módulo ``processador``: representa uma CPU física do simulador.

Cumpre o requisito 1.2 do Projeto A: o sistema possui múltiplos
processadores e cada CPU sem tarefa deve ser **desligada**, com isso
visível no Gantt como hachura cinza.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Optional

from .tcb import TCB


@dataclass
class Processador:
    """
    Modelo de uma CPU.

    Atributos:
        id: Índice da CPU (0..K-1).
        tarefa_em_execucao: TCB que ocupa a CPU neste tick, ou ``None``.
        ligado: Se ``False``, a CPU está desligada (representada como
            hachura cinza no Gantt). É mantida sincronizada com a
            presença de tarefa: tarefa atribuída → ligado=True.
        historico_estado: Lista de tuplas ``(tick, status, task_id)``
            onde ``status`` é ``"executando"``, ``"ligado"`` (idle,
            mas ligado — não usado no Projeto A) ou ``"desligado"``.
            Permite reconstruir a faixa de hachura do Gantt para cada
            CPU sem percorrer o histórico de todas as tarefas.
        ticks_ocupacao: Quantos ticks consecutivos a tarefa atual já
            executou nesta CPU desde o último despacho. Usado pelo
            Projeto B para detectar o fim do quantum (PRIOPEnv);
            zera a cada novo despacho.
    """

    id: int
    tarefa_em_execucao: Optional[TCB] = None
    ligado: bool = False
    historico_estado: list[tuple[int, str, Optional[int]]] = field(default_factory=list)
    ticks_ocupacao: int = 0

    def atribuir_tarefa(self, tcb: TCB, tick_atual: int) -> None:
        """
        Atribui ``tcb`` a esta CPU e a liga.

        Registra no histórico de estado a entrada da tarefa no tick
        atual. Não decrementa o tempo restante — quem faz isso é o
        ``Simulador`` ao chamar ``tcb.executar_um_tick``. Esta
        separação evita que a CPU acumule responsabilidade que é da
        tarefa (princípio do TCB único).

        Todo despacho renova o quantum da CPU (``ticks_ocupacao`` = 0),
        mesmo quando a tarefa é a mesma — semântica de "quantum
        renovado a cada decisão do escalonador" do Projeto B.
        """
        self.tarefa_em_execucao = tcb
        self.ligado = True
        self.ticks_ocupacao = 0
        # Compacta histórico: se já estava executando a mesma tarefa, não duplica.
        if (
            self.historico_estado
            and self.historico_estado[-1][1] == "executando"
            and self.historico_estado[-1][2] == tcb.id
        ):
            return
        self.historico_estado.append((tick_atual, "executando", tcb.id))

    def desligar(self, tick_atual: int) -> None:
        """
        Desliga a CPU (sem tarefa pronta para executar).

        Em sistemas reais isso reduziria consumo; aqui é apenas um
        marcador para o Gantt — requisito 1.2.
        """
        self.tarefa_em_execucao = None
        self.ligado = False
        self.ticks_ocupacao = 0
        if (
            self.historico_estado
            and self.historico_estado[-1][1] == "desligado"
        ):
            return
        self.historico_estado.append((tick_atual, "desligado", None))

    def liberar(self, tick_atual: int) -> None:
        """
        Libera a CPU mantendo-a ligada (estado ocioso intermediário).

        No Projeto A o despachante chama ``desligar`` diretamente
        quando não há prontas, mas este método existe para o Projeto B
        prever situações de ociosidade transitória (esperando E/S).
        """
        self.tarefa_em_execucao = None
        self.ligado = True
        self.ticks_ocupacao = 0

    def esta_ocioso(self) -> bool:
        """Retorna True se a CPU não tem tarefa em execução."""
        return self.tarefa_em_execucao is None

    def clonar(self) -> "Processador":
        """Deep-copy para snapshots (Capítulo 5 do prompt)."""
        return copy.deepcopy(self)

    def __str__(self) -> str:
        tarefa = self.tarefa_em_execucao.id if self.tarefa_em_execucao else "—"
        return f"CPU{self.id}({'ON' if self.ligado else 'OFF'}, t={tarefa})"
