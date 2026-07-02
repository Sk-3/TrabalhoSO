"""
Módulo ``tcb``: define o ``TCB`` (Task Control Block).

O TCB é a estrutura única que armazena **todas** as informações de uma
tarefa antes, durante e depois da execução. Esta é uma exigência direta
do requisito 1.3 do Projeto A: a simulação não deve manter dados sobre
tarefas em estruturas paralelas — tudo deve viver no TCB.

A modelagem segue o Capítulo 5.1 do livro do Maziero: o TCB é o
"identificador único e completo" da tarefa, contendo identidade,
contexto temporal, contexto de prioridade e histórico de execução.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Optional

from .acao import AcaoTarefa
from .estado_tarefa import EstadoTarefa


@dataclass
class TCB:
    """
    Task Control Block — bloco de controle de uma tarefa.

    Atributos:
        id: Identificador inteiro único da tarefa (vem do arquivo de
            configuração).
        cor: Cor RGB em hex sem o `#`, ex.: ``"3366CC"``. Usada para
            pintar a faixa da tarefa no gráfico de Gantt.
        instante_ingresso: Tick (>=0) em que a tarefa chega ao sistema
            (passa de NOVA para PRONTA). Conceito de instante de
            ingresso da Tabela 6.1 do Maziero.
        duracao_total: Tempo de processamento total — o ``t_p`` da
            seção 6.2 do Maziero. Permanece imutável após a criação,
            servindo como referência para métricas e desempates.
        tempo_restante: Quanto ainda falta executar. Decrementado a
            cada tick de CPU. É a chave do escalonamento SRTF
            (Maziero 6.4.4).
        prioridade_estatica: Prioridade fixa definida na configuração
            (escala positiva: maior = mais prioritária — convenção da
            Tabela 6.1 do Maziero).
        prioridade_dinamica: Espelha a estática inicialmente; será
            recalculada pelo PRIOd no Projeto B (envelhecimento).
        estado: Estado atual conforme ``EstadoTarefa``.
        processador_atual: Id do processador onde executa, ou ``None``
            se não está em CPU.
        instante_inicio_execucao: Primeiro tick em que pegou CPU.
            Útil para calcular tempo de espera (Maziero 6.3).
        instante_termino: Tick em que terminou.
        lista_eventos_brutos: Strings cruas vindas da configuração
            (campo ``lista_eventos``). Mantidas para exibição/log; a
            versão interpretada fica em ``acoes``.
        historico_execucao: Lista de tuplas ``(tick_inicio, tick_fim,
            processador_id)`` que descreve cada faixa contínua em CPU.
            É o que o Gantt consulta para desenhar.

    Atributos do Projeto B:
        acoes: Ações (E/S e mutex) interpretadas do arquivo, na ordem
            de declaração (reqs. B-2.5 e B-3.5).
        indice_proxima_acao: Índice da primeira ação ainda não
            executada — as ações disparam em ordem, uma única vez.
        motivo_suspensao: ``"ES"`` ou ``"MUTEX"`` enquanto SUSPENSA
            (distinção gráfica exigida pelos reqs. B-2.9 e B-3.8);
            ``None`` fora de suspensão automática.
        tick_retorno_es: Tick global em que a E/S corrente termina e a
            IRQ acorda a tarefa (req. B-3.4). ``None`` fora de E/S.
        mutex_esperando: Id do mutex pelo qual a tarefa está bloqueada,
            ou ``None``.
        mutexes_possuidos: Ids dos mutexes que a tarefa detém agora.
        historico_suspensao: Tuplas ``(tick_inicio, tick_fim, motivo)``
            para o Gantt pintar as janelas de suspensão; ``tick_fim``
            é ``None`` enquanto a suspensão está aberta.

    Por que ``dataclass``? Concentra atributos em um único ponto de
    declaração, gera ``__init__``/``__repr__`` automaticamente e
    mantém o código curto sem perder type hints — exigência da seção
    13 do prompt.
    """

    id: int
    cor: str
    instante_ingresso: int
    duracao_total: int
    tempo_restante: int
    prioridade_estatica: int
    prioridade_dinamica: int
    estado: EstadoTarefa = EstadoTarefa.NOVA
    processador_atual: Optional[int] = None
    instante_inicio_execucao: Optional[int] = None
    instante_termino: Optional[int] = None
    lista_eventos_brutos: list[str] = field(default_factory=list)
    historico_execucao: list[tuple[int, int, int]] = field(default_factory=list)
    # --- Projeto B -----------------------------------------------------
    acoes: list[AcaoTarefa] = field(default_factory=list)
    indice_proxima_acao: int = 0
    motivo_suspensao: Optional[str] = None
    tick_retorno_es: Optional[int] = None
    mutex_esperando: Optional[int] = None
    mutexes_possuidos: list[int] = field(default_factory=list)
    historico_suspensao: list[tuple[int, Optional[int], str]] = field(
        default_factory=list
    )

    # ------------------------------------------------------------------
    # Operações de execução
    # ------------------------------------------------------------------
    def executar_um_tick(self, processador_id: int, tick_atual: int) -> None:
        """
        Marca a tarefa como tendo executado um tick na CPU indicada.

        Decrementa ``tempo_restante`` e atualiza o histórico de
        execução. Se for a primeira vez que a tarefa pega CPU, registra
        ``instante_inicio_execucao``.

        Por que estender a faixa do histórico em vez de adicionar uma
        nova entrada por tick? Para que o Gantt desenhe uma única
        barra contígua quando a tarefa permanece na mesma CPU em ticks
        consecutivos — economiza dezenas de retângulos e mantém o
        gráfico limpo.
        """
        if self.estado != EstadoTarefa.EXECUTANDO:
            self.estado = EstadoTarefa.EXECUTANDO
        self.processador_atual = processador_id
        if self.instante_inicio_execucao is None:
            self.instante_inicio_execucao = tick_atual

        # Estende a última faixa contínua se possível.
        if (
            self.historico_execucao
            and self.historico_execucao[-1][1] == tick_atual
            and self.historico_execucao[-1][2] == processador_id
        ):
            ini, _fim, cpu = self.historico_execucao[-1]
            self.historico_execucao[-1] = (ini, tick_atual + 1, cpu)
        else:
            self.historico_execucao.append((tick_atual, tick_atual + 1, processador_id))

        self.tempo_restante -= 1

    def marcar_terminada(self, tick_atual: int) -> None:
        """Marca a tarefa como TERMINADA, registrando o tick."""
        self.estado = EstadoTarefa.TERMINADA
        self.instante_termino = tick_atual
        self.processador_atual = None

    def marcar_pronta(self) -> None:
        """Coloca a tarefa em estado PRONTA (saiu da CPU sem terminar)."""
        if self.estado != EstadoTarefa.TERMINADA:
            self.estado = EstadoTarefa.PRONTA
        self.processador_atual = None

    # ------------------------------------------------------------------
    # Projeto B: relógio local e ações
    # ------------------------------------------------------------------
    def tempo_executado(self) -> int:
        """
        Ticks de CPU já consumidos pela tarefa.

        É o "relógio local" contra o qual os instantes das ações são
        comparados (reqs. B-2.4 e B-3.3: instantes relativos ao início
        da tarefa).
        """
        return self.duracao_total - self.tempo_restante

    def acoes_devidas(self) -> list[AcaoTarefa]:
        """
        Ações pendentes cujo instante já foi alcançado.

        Retorna (sem consumir) as ações com ``instante <=``
        ``tempo_executado()``, na ordem do arquivo. O simulador as
        consome via ``consumir_acao`` conforme as executa.
        """
        devidas: list[AcaoTarefa] = []
        exec_atual = self.tempo_executado()
        for acao in self.acoes[self.indice_proxima_acao:]:
            if acao.instante <= exec_atual:
                devidas.append(acao)
            else:
                break
        return devidas

    def consumir_acao(self) -> None:
        """Marca a próxima ação pendente como executada."""
        self.indice_proxima_acao += 1

    def suspender(self, tick_atual: int, motivo: str) -> None:
        """
        Suspende a tarefa (E/S ou mutex), abrindo a janela no histórico.

        ``motivo`` é ``"ES"`` ou ``"MUTEX"`` — usado para diferenciar
        os padrões de preenchimento no Gantt (reqs. B-2.9 e B-3.8).
        """
        self.estado = EstadoTarefa.SUSPENSA
        self.motivo_suspensao = motivo
        self.processador_atual = None
        self.historico_suspensao.append((tick_atual, None, motivo))

    def acordar(self, tick_atual: int) -> None:
        """
        Acorda a tarefa suspensa (IRQ de E/S ou concessão de mutex).

        Fecha a janela de suspensão aberta e devolve a tarefa à fila
        de prontas.
        """
        if self.historico_suspensao and self.historico_suspensao[-1][1] is None:
            ini, _fim, motivo = self.historico_suspensao[-1]
            self.historico_suspensao[-1] = (ini, tick_atual, motivo)
        self.motivo_suspensao = None
        self.tick_retorno_es = None
        self.mutex_esperando = None
        if self.estado == EstadoTarefa.SUSPENSA:
            self.estado = EstadoTarefa.PRONTA

    # ------------------------------------------------------------------
    # Predicados
    # ------------------------------------------------------------------
    def esta_pronta(self) -> bool:
        """Retorna True se a tarefa está disponível para receber CPU."""
        return self.estado == EstadoTarefa.PRONTA

    def esta_executando(self) -> bool:
        """Retorna True se a tarefa está executando."""
        return self.estado == EstadoTarefa.EXECUTANDO

    def terminou(self) -> bool:
        """Retorna True se a tarefa concluiu sua execução."""
        return self.estado == EstadoTarefa.TERMINADA

    def esta_nova(self) -> bool:
        """Retorna True se a tarefa ainda não foi admitida."""
        return self.estado == EstadoTarefa.NOVA

    # ------------------------------------------------------------------
    # Cópia para snapshots
    # ------------------------------------------------------------------
    def clonar(self) -> "TCB":
        """
        Retorna um deep-copy do TCB.

        Usado pelo ``Snapshot`` para fotografar o estado em cada tick
        sem que mutações posteriores afetem fotos passadas.
        """
        return copy.deepcopy(self)

    # ------------------------------------------------------------------
    # Métricas (úteis para o painel de tarefas)
    # ------------------------------------------------------------------
    def turnaround(self) -> Optional[int]:
        """
        Tempo de turnaround = ``instante_termino - instante_ingresso``.

        Conceito da seção 6.3 do Maziero. Retorna ``None`` se a tarefa
        ainda não terminou.
        """
        if self.instante_termino is None:
            return None
        return self.instante_termino - self.instante_ingresso

    def __str__(self) -> str:
        return (
            f"TCB(id={self.id}, estado={self.estado}, "
            f"restante={self.tempo_restante}/{self.duracao_total}, "
            f"prio={self.prioridade_estatica}, cpu={self.processador_atual})"
        )
