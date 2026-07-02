"""
Módulo ``snapshot``: foto imutável do sistema em um tick.

Cumpre o requisito 1.5.2: avançar/retroceder com impacto no relógio.
Estratégia: o ``Simulador`` salva um ``Snapshot`` antes de processar
cada tick. ``Historico`` mantém esses snapshots em uma lista indexada
por tick — voltar no tempo é apenas escolher outro índice.

Por que ``deepcopy``? Porque os TCBs e processadores são mutáveis e
queremos que cada snapshot seja independente. O custo de memória é
aceitável para o porte de simulações didáticas (poucas dezenas de
tarefas, centenas de ticks).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .mutex import Mutex
from .processador import Processador
from .tcb import TCB
from .evento import Evento


@dataclass
class Snapshot:
    """
    Foto do sistema antes de processar um tick.

    Atributos:
        tick: Tick associado a esta foto (o instante imediatamente
            anterior à execução).
        tarefas: Cópias profundas de cada TCB.
        processadores: Cópias profundas de cada CPU.
        eventos_acumulados: Todos os eventos emitidos até este tick
            (cópia, para que mutações futuras não os alterem).
        mutexes: Cópias profundas dos mutexes (Projeto B) — dono e
            fila de espera fazem parte do estado que precisa voltar
            no tempo junto com as tarefas.
    """

    tick: int
    tarefas: list[TCB] = field(default_factory=list)
    processadores: list[Processador] = field(default_factory=list)
    eventos_acumulados: list[Evento] = field(default_factory=list)
    mutexes: dict[int, Mutex] = field(default_factory=dict)

    @classmethod
    def capturar(
        cls,
        tick: int,
        tarefas: list[TCB],
        processadores: list[Processador],
        eventos: list[Evento],
        mutexes: dict[int, Mutex] | None = None,
    ) -> "Snapshot":
        """
        Cria um snapshot a partir do estado vivo.

        Faz deep-copy de tudo. Os eventos são imutáveis na prática,
        mas a lista é copiada para evitar aliasing.
        """
        return cls(
            tick=tick,
            tarefas=[t.clonar() for t in tarefas],
            processadores=[p.clonar() for p in processadores],
            eventos_acumulados=copy.deepcopy(eventos),
            mutexes={k: m.clonar() for k, m in (mutexes or {}).items()},
        )

    def restaurar_em(
        self,
        tarefas_dest: list[TCB],
        processadores_dest: list[Processador],
        eventos_dest: list[Evento],
        mutexes_dest: dict[int, Mutex] | None = None,
    ) -> None:
        """
        Sobrescreve as listas de destino com os dados deste snapshot.

        Mantém as listas (não substitui as referências), pois o
        ``Simulador`` e a GUI guardam referências para essas listas.
        Aqui esvaziamos e re-preenchemos in-place com cópias para que
        operações futuras não corrompam o snapshot.
        """
        tarefas_dest.clear()
        tarefas_dest.extend(t.clonar() for t in self.tarefas)
        processadores_dest.clear()
        processadores_dest.extend(p.clonar() for p in self.processadores)
        # Religa cada CPU ao TCB da lista oficial de tarefas: o clone do
        # processador carrega um deep-copy próprio do TCB, e se ele
        # ficasse pendurado ali a CPU passaria a executar um "fantasma"
        # fora de ``tarefas_dest`` (a tarefa oficial nunca avançaria).
        por_id = {t.id: t for t in tarefas_dest}
        for p in processadores_dest:
            if p.tarefa_em_execucao is not None:
                p.tarefa_em_execucao = por_id.get(p.tarefa_em_execucao.id)
        eventos_dest.clear()
        eventos_dest.extend(copy.deepcopy(self.eventos_acumulados))
        if mutexes_dest is not None:
            mutexes_dest.clear()
            mutexes_dest.update({k: m.clonar() for k, m in self.mutexes.items()})

    def __str__(self) -> str:
        return (
            f"Snapshot(t={self.tick}, "
            f"tarefas={len(self.tarefas)}, cpus={len(self.processadores)}, "
            f"eventos={len(self.eventos_acumulados)})"
        )
