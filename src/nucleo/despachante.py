"""
Módulo ``despachante``: distribui tarefas prontas pelos processadores.

Cumpre o requisito 4.6: em cada tick, com K processadores e N prontas,
atribuir as ``min(K, N)`` tarefas selecionadas pelo escalonador. Quem
sobrar deixa a CPU desligada (req. 1.2).

A separação despachante / escalonador segue a divisão clássica do
livro do Maziero (Capítulo 6): o **escalonador** decide quem; o
**despachante** efetiva (carrega contexto, marca CPU). Aqui isso se
traduz em duas classes distintas para que o ``Escalonador`` permaneça
puro (sem efeitos colaterais).
"""

from __future__ import annotations

import logging
from typing import Optional

from ..escalonadores.base import Escalonador
from ..modelo.evento import (
    EventoProcessadorDesligado,
    EventoSorteio,
    EventoTrocaContexto,
)
from ..modelo.processador import Processador
from ..modelo.tcb import TCB

logger = logging.getLogger(__name__)


class Despachante:
    """
    Atribui tarefas prontas às CPUs no início de cada tick.

    Não decrementa tempo restante — quem faz isso é o ``Simulador``
    chamando ``tcb.executar_um_tick`` após o despacho.
    """

    def __init__(self, escalonador: Escalonador) -> None:
        """Guarda o escalonador que decidirá quem ocupa cada CPU."""
        self._escalonador = escalonador

    @property
    def escalonador(self) -> Escalonador:
        """Escalonador atualmente em uso."""
        return self._escalonador

    def trocar_escalonador(self, novo: Escalonador) -> None:
        """
        Troca o escalonador em tempo de execução.

        Útil para o Projeto B; no Projeto A não é exposto na GUI.
        """
        self._escalonador = novo

    def despachar(
        self,
        prontas: list[TCB],
        processadores: list[Processador],
        tick_atual: int,
        quantum: Optional[int] = None,
    ) -> list:
        """
        Atribui prontas a CPUs e devolve a lista de eventos gerados.

        Estratégia (requisito 4.6):
          1. Para cada CPU (em ordem), chama o escalonador uma vez.
          2. Remove a tarefa selecionada da lista de prontas.
          3. Atribui à CPU.
          4. Se sobrar CPU sem prontas, desliga.

        ``quantum`` (Projeto B): quando o escalonador declara
        ``preempta_por_quantum`` e a tarefa da CPU esgotou o quantum
        (``ticks_ocupacao >= quantum``), ela perde a vantagem de
        "tarefa em execução" no desempate — continua concorrendo pelas
        ``prontas``, mas em pé de igualdade com as demais.

        Eventos emitidos:
          - ``EventoTrocaContexto`` quando uma CPU trocou de tarefa.
          - ``EventoSorteio`` quando o escalonador recorreu a sorteio.
          - ``EventoProcessadorDesligado`` quando uma CPU desligou.

        A lista ``prontas`` é mutada (tarefas escolhidas saem).
        """
        eventos: list = []
        # Ids já atribuídos a alguma CPU neste tick: uma tarefa que uma
        # CPU anterior do loop tomou não pode ser oferecida de novo ao
        # escalonador (via ``em_execucao``), senão a mesma tarefa acaba
        # em duas CPUs ao mesmo tempo.
        atribuidas: set[int] = set()

        for cpu in processadores:
            if not prontas:
                # Sem trabalho: desliga (e emite evento só se mudou de estado).
                if cpu.ligado:
                    eventos.append(
                        EventoProcessadorDesligado(
                            tick=tick_atual,
                            descricao=f"CPU{cpu.id} desligada (sem prontas).",
                            processador_id=cpu.id,
                        )
                    )
                cpu.desligar(tick_atual)
                continue

            anterior = cpu.tarefa_em_execucao
            # Se a tarefa anterior terminou, ou se outra CPU deste loop
            # já a tomou para si, o escalonador não a vê.
            anterior_disponivel = (
                anterior is not None
                and not anterior.terminou()
                and anterior.id not in atribuidas
            )
            # Quantum esgotado (Projeto B): a anterior segue candidata
            # (está em ``prontas``), mas sem o bônus de desempate.
            quantum_esgotado = (
                quantum is not None
                and self._escalonador.preempta_por_quantum
                and cpu.ticks_ocupacao >= quantum
            )
            em_execucao_arg = (
                anterior if (anterior_disponivel and not quantum_esgotado) else None
            )

            escolhida, sorteou = self._escalonador.selecionar_proxima(
                prontas=prontas,
                em_execucao=em_execucao_arg,
                tick_atual=tick_atual,
            )

            if sorteou:
                eventos.append(
                    EventoSorteio(
                        tick=tick_atual,
                        descricao=(
                            f"Sorteio para desempate na CPU{cpu.id}; "
                            f"escolhida tarefa {escolhida.id}."
                        ),
                        tarefa_id=escolhida.id,
                        processador_id=cpu.id,
                    )
                )

            # Detectar troca de contexto: anterior diferente da escolhida.
            # Só é preempção se a anterior ainda pertencia a esta CPU —
            # se outra CPU já a levou, ela continua executando lá.
            if anterior_disponivel and anterior.id != escolhida.id:
                eventos.append(
                    EventoTrocaContexto(
                        tick=tick_atual,
                        descricao=(
                            f"CPU{cpu.id}: tarefa {anterior.id} preemptada "
                            f"por tarefa {escolhida.id}."
                        ),
                        tarefa_id=anterior.id,
                        processador_id=cpu.id,
                    )
                )
                # Anterior volta para PRONTA e fica disponível ao próximo tick.
                anterior.marcar_pronta()
                # NÃO reinserimos em ``prontas`` agora — esta lista é da
                # **decisão** deste tick; quem vai recolocar é o
                # Simulador no próximo tick.

            # Remove a escolhida das prontas e atribui à CPU.
            try:
                prontas.remove(escolhida)
            except ValueError:
                # Pode ocorrer se a "escolhida" era a em_execucao (não
                # estava em prontas). Ok, nada a remover.
                pass

            cpu.atribuir_tarefa(escolhida, tick_atual)
            atribuidas.add(escolhida.id)
            logger.debug(
                "t=%d CPU%d -> tarefa %d (sorteio=%s)",
                tick_atual,
                cpu.id,
                escolhida.id,
                sorteou,
            )

        return eventos
