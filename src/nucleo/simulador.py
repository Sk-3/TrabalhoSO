"""
Módulo ``simulador``: motor que orquestra a simulação.

Loop por tick (Projetos A e B):
    1. Salvar snapshot do estado atual (inclui mutexes).
    2. Processar IRQs de fim de E/S (tarefas acordam — req. B-3.4).
    3. Admitir tarefas com ``instante_ingresso == tick_atual``.
    4. Se o escalonador foi **ativado**, despachar prontas às CPUs e
       aplicar o envelhecimento (PRIOPEnv — req. B-1).
    5. Executar as ações devidas de cada tarefa em CPU (E/S e mutex —
       reqs. B-2 e B-3); CPUs liberadas por suspensão são reabastecidas
       na hora (req. 1.2: minimizar ociosidade).
    6. Executar um tick em cada CPU ligada.
    7. Verificar términos (liberando mutexes da tarefa terminada).
    8. Avançar relógio e detectar fim normal ou impasse.

**Ativação do escalonador** (Projeto B): para escaladores com
``reavalia_somente_em_ativacao`` (PRIOPEnv), o despacho só ocorre
quando algo muda — chegada, despertar, CPU vaga ou quantum esgotado —
seguindo a nota da Figura 6.8 do Maziero ("as prioridades só são
reavaliadas quando uma tarefa inicia ou encerra"). SRTF/PRIOp mantêm o
comportamento do Projeto A: despacho a cada tick.

Modos:
    - Passo-a-passo: ``avancar_um_tick``.
    - Completo: ``executar_ate_terminar``.

Edição em qualquer ponto (req. 3.4): ``aplicar_edicao_tcb`` invalida
snapshots futuros e segue dali.
"""

from __future__ import annotations

import logging
from typing import Optional

from ..escalonadores.base import Escalonador
from ..io.parser_config import ConfiguracaoSimulacao
from ..modelo.acao import TipoAcao
from ..modelo.estado_tarefa import EstadoTarefa
from ..modelo.evento import (
    Evento,
    EventoChegada,
    EventoFimES,
    EventoImpasse,
    EventoInicioES,
    EventoMutexBloqueio,
    EventoMutexLock,
    EventoMutexUnlock,
    EventoProcessadorDesligado,
    EventoSorteio,
    EventoTermino,
)
from ..modelo.mutex import Mutex
from ..modelo.processador import Processador
from ..modelo.relogio import RelogioGlobal
from ..modelo.snapshot import Snapshot
from ..modelo.tcb import TCB
from .despachante import Despachante
from .historico import Historico

logger = logging.getLogger(__name__)


class Simulador:
    """
    Motor de simulação.

    Atributos públicos (consumidos pela GUI):
        relogio: ``RelogioGlobal``.
        tarefas: lista de TCBs (sob mutação).
        processadores: lista de ``Processador``.
        eventos: lista cumulativa de ``Evento``.
        mutexes: dicionário ``id -> Mutex`` (Projeto B).
        historico: ``Historico`` de snapshots.
        configuracao: ``ConfiguracaoSimulacao`` original.
    """

    def __init__(
        self,
        configuracao: ConfiguracaoSimulacao,
        escalonador: Escalonador,
    ) -> None:
        """Monta o estado inicial (tarefas clonadas, CPUs, histórico vazio)."""
        self.configuracao = configuracao
        self.relogio = RelogioGlobal()
        self.tarefas: list[TCB] = [t.clonar() for t in configuracao.tarefas]
        self.processadores: list[Processador] = [
            Processador(id=i) for i in range(configuracao.qtde_cpus)
        ]
        self.eventos: list[Evento] = []
        self.mutexes: dict[int, Mutex] = {}
        self.historico = Historico()
        # O alpha do arquivo alimenta o envelhecimento (req. B-1.1);
        # escaladores que não envelhecem simplesmente o ignoram.
        escalonador.alpha = configuracao.alpha
        self._despachante = Despachante(escalonador)
        self._terminou = False
        # Força uma ativação do escalonador no próximo tick (usado no
        # início, após edições, retrocessos e despertares por mutex).
        self._forcar_ativacao = True

    # ------------------------------------------------------------------
    # Propriedades de conveniência
    # ------------------------------------------------------------------
    @property
    def escalonador(self) -> Escalonador:
        """Escalonador em uso (delegado ao despachante)."""
        return self._despachante.escalonador

    def trocar_escalonador(self, novo: Escalonador) -> None:
        """Troca o escalonador em tempo de execução."""
        novo.alpha = self.configuracao.alpha
        self._despachante.trocar_escalonador(novo)
        self._forcar_ativacao = True

    def todas_terminaram(self) -> bool:
        """
        True se nenhuma tarefa pode mais executar.

        Tarefas SUSPENSAS só contam como inertes se não há IRQ futura
        (``tick_retorno_es``) — uma tarefa em E/S vai acordar sozinha
        e, portanto, o sistema ainda está vivo. Um impasse (todas as
        restantes bloqueadas em mutex) também conta como fim: nada
        mais pode progredir.
        """
        return all(
            t.terminou()
            or (t.estado == EstadoTarefa.SUSPENSA and t.tick_retorno_es is None)
            for t in self.tarefas
        )

    def tick_atual(self) -> int:
        """Tick corrente do relógio global."""
        return self.relogio.tick_atual()

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------
    def avancar_um_tick(self) -> list[Evento]:
        """
        Executa um tick. Retorna os eventos gerados neste tick.

        Os eventos também são acumulados em ``self.eventos``.
        """
        if self._terminou:
            logger.info("Simulação já encerrada; avancar_um_tick é no-op.")
            return []

        tick = self.relogio.tick_atual()
        eventos_do_tick: list[Evento] = []

        # 1. Snapshot ANTES de modificar estado.
        snap = Snapshot.capturar(
            tick=tick,
            tarefas=self.tarefas,
            processadores=self.processadores,
            eventos=self.eventos,
            mutexes=self.mutexes,
        )
        # Só registra se o tick ainda não foi salvo (evita duplicar
        # após uma operação de retroceder).
        if self.historico.buscar(tick) is None:
            self.historico.registrar(snap)

        # 2. IRQs de fim de E/S (req. B-3.4): a operação termina e a
        # tarefa volta a PRONTA "no instante imediatamente depois do
        # término" — ou seja, neste tick ela já pode ser despachada.
        houve_despertar = False
        for t in self.tarefas:
            if (
                t.estado == EstadoTarefa.SUSPENSA
                and t.tick_retorno_es is not None
                and t.tick_retorno_es <= tick
            ):
                t.acordar(tick)
                houve_despertar = True
                eventos_do_tick.append(
                    EventoFimES(
                        tick=tick,
                        descricao=(
                            f"IRQ: E/S da tarefa {t.id} terminou; "
                            f"tarefa pronta novamente."
                        ),
                        tarefa_id=t.id,
                    )
                )

        # 3. Admitir novas tarefas (NOVA -> PRONTA).
        houve_chegada = False
        for t in self.tarefas:
            if t.estado == EstadoTarefa.NOVA and t.instante_ingresso <= tick:
                t.estado = EstadoTarefa.PRONTA
                houve_chegada = True
                eventos_do_tick.append(
                    EventoChegada(
                        tick=tick,
                        descricao=f"Tarefa {t.id} chegou ao sistema.",
                        tarefa_id=t.id,
                    )
                )

        # 4. Despacho — somente quando o escalonador é ativado.
        if self._escalonador_ativado(houve_chegada, houve_despertar):
            self._forcar_ativacao = False
            eventos_do_tick.extend(self._despachar_e_envelhecer(tick))

        # 5. Ações devidas (E/S e mutex — reqs. B-2 e B-3), com
        # reabastecimento imediato de CPUs liberadas por suspensão.
        eventos_do_tick.extend(self._processar_acoes(tick))

        # 6. Executar um tick em cada CPU ligada.
        for cpu in self.processadores:
            if cpu.ligado and cpu.tarefa_em_execucao is not None:
                cpu.tarefa_em_execucao.executar_um_tick(cpu.id, tick)
                cpu.ticks_ocupacao += 1

        # 7. Verificar términos.
        for cpu in self.processadores:
            t = cpu.tarefa_em_execucao
            if t is not None and t.tempo_restante <= 0:
                eventos_do_tick.extend(self._encerrar_tarefa(t, cpu, tick))

        # 8. Avançar relógio.
        self.eventos.extend(eventos_do_tick)
        self.relogio.avancar()

        # Atualizar tarefas que continuam executando: o estado pode
        # ter ficado como PRONTA durante o passo 4. Aqui voltamos a
        # EXECUTANDO se a CPU as mantém.
        for cpu in self.processadores:
            if cpu.tarefa_em_execucao is not None:
                cpu.tarefa_em_execucao.estado = EstadoTarefa.EXECUTANDO

        # Verifica encerramento global (fim normal ou impasse).
        eventos_do_tick.extend(self._verificar_encerramento())

        return eventos_do_tick

    # ------------------------------------------------------------------
    # Fases do tick (auxiliares)
    # ------------------------------------------------------------------
    def _escalonador_ativado(
        self, houve_chegada: bool, houve_despertar: bool
    ) -> bool:
        """
        Decide se o despacho deve ocorrer neste tick.

        Escalonadores por tick (SRTF/PRIOp) são sempre ativados. Os
        por ativação (PRIOPEnv) só quando: chegada, despertar, CPU
        vaga (término/suspensão anterior), quantum esgotado, ou uma
        ativação forçada (início, edição, retrocesso, concessão de
        mutex).
        """
        esc = self.escalonador
        if not esc.reavalia_somente_em_ativacao:
            return True
        if self._forcar_ativacao or houve_chegada or houve_despertar:
            return True
        quantum = self.configuracao.quantum
        if esc.preempta_por_quantum and any(
            cpu.tarefa_em_execucao is not None and cpu.ticks_ocupacao >= quantum
            for cpu in self.processadores
        ):
            return True
        ha_prontas = any(
            t.estado == EstadoTarefa.PRONTA for t in self.tarefas
        )
        for cpu in self.processadores:
            if cpu.tarefa_em_execucao is None and (cpu.ligado or ha_prontas):
                return True
        return False

    def _despachar_e_envelhecer(self, tick: int) -> list[Evento]:
        """
        Executa uma ativação completa: uniformiza estados, despacha e
        aplica o envelhecimento (hook ``reavaliar_apos_despacho``).
        """
        eventos: list[Evento] = []

        prontas = [t for t in self.tarefas if t.estado == EstadoTarefa.PRONTA]
        # Inclui as em execução (se não terminaram) — o escalonador
        # decide se preempta. Após o despacho, quem ficar em CPU volta
        # a EXECUTANDO no fim do tick.
        for cpu in self.processadores:
            t = cpu.tarefa_em_execucao
            if t is not None and not t.terminou() and t not in prontas:
                prontas.append(t)
        for t in prontas:
            if t.estado == EstadoTarefa.EXECUTANDO:
                t.estado = EstadoTarefa.PRONTA

        if prontas or any(cpu.ligado for cpu in self.processadores):
            eventos.extend(
                self._despachante.despachar(
                    prontas=prontas,
                    processadores=self.processadores,
                    tick_atual=tick,
                    quantum=self.configuracao.quantum,
                )
            )

        # Envelhecimento (PRIOPEnv): escolhidas rejuvenescem,
        # preteridas envelhecem. No-op para SRTF/PRIOp.
        ids_em_cpu = {
            cpu.tarefa_em_execucao.id
            for cpu in self.processadores
            if cpu.tarefa_em_execucao is not None
        }
        escolhidas = [t for t in self.tarefas if t.id in ids_em_cpu]
        preteridas = [
            t
            for t in self.tarefas
            if t.estado == EstadoTarefa.PRONTA and t.id not in ids_em_cpu
        ]
        self.escalonador.reavaliar_apos_despacho(escolhidas, preteridas)
        return eventos

    def _processar_acoes(self, tick: int) -> list[Evento]:
        """
        Executa as ações devidas das tarefas em CPU (fase 5).

        Uma ação de instante ``x`` dispara quando a tarefa já executou
        ``x`` ticks e está de posse de uma CPU — em conformidade com os
        reqs. B-2.6 e B-3.6: primeiro a tarefa (re)inicia, depois as
        ações são executadas, na ordem do arquivo (B-2.5/B-3.5).

        Se uma ação suspende a tarefa (E/S ou mutex ocupado), a CPU é
        reabastecida imediatamente com outra pronta (req. 1.2) — e a
        recém-chegada pode, por sua vez, ter ações devidas, por isso o
        laço interno.
        """
        eventos: list[Evento] = []
        for cpu in self.processadores:
            while cpu.tarefa_em_execucao is not None:
                suspendeu = self._executar_acoes_devidas(
                    cpu.tarefa_em_execucao, cpu, tick, eventos
                )
                if not suspendeu:
                    break
                self._reabastecer_cpu(cpu, tick, eventos)
        return eventos

    def _executar_acoes_devidas(
        self,
        tarefa: TCB,
        cpu: Processador,
        tick: int,
        eventos: list[Evento],
    ) -> bool:
        """
        Consome as ações devidas de ``tarefa``. Retorna ``True`` se
        alguma ação suspendeu a tarefa (ela saiu da CPU).
        """
        while True:
            devidas = tarefa.acoes_devidas()
            if not devidas:
                return False
            acao = devidas[0]
            tarefa.consumir_acao()

            if acao.tipo == TipoAcao.ES:
                # Início de E/S: suspende por ``duracao`` ticks; a IRQ
                # acorda a tarefa em tick + duracao (req. B-3.4).
                tarefa.suspender(tick, "ES")
                tarefa.tick_retorno_es = tick + acao.duracao
                cpu.tarefa_em_execucao = None
                # Suspensão é uma ativação do escalonador: o próximo
                # tick reavalia prioridades (PRIOPEnv).
                self._forcar_ativacao = True
                eventos.append(
                    EventoInicioES(
                        tick=tick,
                        descricao=(
                            f"Tarefa {tarefa.id} iniciou E/S "
                            f"({acao.texto_original}); suspensa até o "
                            f"tick {tarefa.tick_retorno_es}."
                        ),
                        tarefa_id=tarefa.id,
                        processador_id=cpu.id,
                    )
                )
                return True

            if acao.tipo == TipoAcao.MUTEX_LOCK:
                mutex = self._obter_mutex(acao.mutex_id)
                if mutex.adquirir(tarefa.id):
                    if acao.mutex_id not in tarefa.mutexes_possuidos:
                        tarefa.mutexes_possuidos.append(acao.mutex_id)
                    eventos.append(
                        EventoMutexLock(
                            tick=tick,
                            descricao=(
                                f"Tarefa {tarefa.id} adquiriu o mutex "
                                f"{acao.mutex_id}."
                            ),
                            tarefa_id=tarefa.id,
                            processador_id=cpu.id,
                            mutex_id=acao.mutex_id,
                        )
                    )
                    continue  # segue executando; pode haver mais ações
                # Mutex ocupado: suspende e entra na fila (req. B-2.7).
                mutex.enfileirar(tarefa.id)
                tarefa.suspender(tick, "MUTEX")
                tarefa.mutex_esperando = acao.mutex_id
                cpu.tarefa_em_execucao = None
                self._forcar_ativacao = True
                eventos.append(
                    EventoMutexBloqueio(
                        tick=tick,
                        descricao=(
                            f"Tarefa {tarefa.id} bloqueada: mutex "
                            f"{acao.mutex_id} pertence à tarefa "
                            f"{mutex.dono}."
                        ),
                        tarefa_id=tarefa.id,
                        processador_id=cpu.id,
                        mutex_id=acao.mutex_id,
                    )
                )
                return True

            if acao.tipo == TipoAcao.MUTEX_UNLOCK:
                eventos.extend(
                    self._liberar_mutex(tarefa, acao.mutex_id, tick)
                )
                continue

    def _reabastecer_cpu(
        self, cpu: Processador, tick: int, eventos: list[Evento]
    ) -> None:
        """
        Ocupa uma CPU liberada por suspensão no meio do tick.

        Escolhe entre as prontas com o mesmo escalonador (sem o bônus
        de "em execução": a CPU está vazia). Sem prontas, a CPU é
        desligada (req. 1.2). A escolhida rejuvenesce (PRIOPEnv); as
        demais não envelhecem de novo aqui — o envelhecimento pleno da
        suspensão acontece na ativação do próximo tick.

        Tarefas já atribuídas a outra CPU ficam de fora: no meio do
        tick elas ainda podem constar como PRONTA (o estado só volta a
        EXECUTANDO no fim do tick), e sem este filtro a mesma tarefa
        acabaria em duas CPUs.
        """
        ids_em_cpu = {
            c.tarefa_em_execucao.id
            for c in self.processadores
            if c.tarefa_em_execucao is not None
        }
        prontas = [
            t
            for t in self.tarefas
            if t.estado == EstadoTarefa.PRONTA and t.id not in ids_em_cpu
        ]
        if not prontas:
            if cpu.ligado:
                eventos.append(
                    EventoProcessadorDesligado(
                        tick=tick,
                        descricao=f"CPU{cpu.id} desligada (sem prontas).",
                        processador_id=cpu.id,
                    )
                )
            cpu.desligar(tick)
            return
        escolhida, sorteou = self.escalonador.selecionar_proxima(
            prontas=prontas, em_execucao=None, tick_atual=tick
        )
        if sorteou:
            eventos.append(
                EventoSorteio(
                    tick=tick,
                    descricao=(
                        f"Sorteio para desempate na CPU{cpu.id}; "
                        f"escolhida tarefa {escolhida.id}."
                    ),
                    tarefa_id=escolhida.id,
                    processador_id=cpu.id,
                )
            )
        cpu.atribuir_tarefa(escolhida, tick)
        self.escalonador.reavaliar_apos_despacho([escolhida], [])

    def _obter_mutex(self, mutex_id: int) -> Mutex:
        """Retorna (criando sob demanda) o mutex de número ``mutex_id``."""
        if mutex_id not in self.mutexes:
            self.mutexes[mutex_id] = Mutex(id=mutex_id)
        return self.mutexes[mutex_id]

    def _liberar_mutex(
        self, tarefa: TCB, mutex_id: int, tick: int
    ) -> list[Evento]:
        """
        Libera ``mutex_id`` em nome de ``tarefa`` (req. B-2.3).

        Se houver fila, a posse passa à primeira tarefa, que é acordada
        e ficará pronta para o próximo despacho. Liberar um mutex que a
        tarefa não possui gera um evento de aviso (erro de configuração
        visível ao usuário) e nada muda.
        """
        eventos: list[Evento] = []
        mutex = self._obter_mutex(mutex_id)
        if mutex.dono != tarefa.id:
            eventos.append(
                EventoMutexUnlock(
                    tick=tick,
                    descricao=(
                        f"Tarefa {tarefa.id} tentou liberar o mutex "
                        f"{mutex_id} sem possuí-lo — ação ignorada."
                    ),
                    tarefa_id=tarefa.id,
                    mutex_id=mutex_id,
                )
            )
            return eventos

        proxima_id = mutex.liberar(tarefa.id)
        if mutex_id in tarefa.mutexes_possuidos:
            tarefa.mutexes_possuidos.remove(mutex_id)
        eventos.append(
            EventoMutexUnlock(
                tick=tick,
                descricao=f"Tarefa {tarefa.id} liberou o mutex {mutex_id}.",
                tarefa_id=tarefa.id,
                mutex_id=mutex_id,
            )
        )
        if proxima_id is not None:
            proxima = next(t for t in self.tarefas if t.id == proxima_id)
            if mutex_id not in proxima.mutexes_possuidos:
                proxima.mutexes_possuidos.append(mutex_id)
            proxima.acordar(tick)
            # Despertar é uma ativação do escalonador.
            self._forcar_ativacao = True
            eventos.append(
                EventoMutexLock(
                    tick=tick,
                    descricao=(
                        f"Mutex {mutex_id} concedido à tarefa "
                        f"{proxima_id}, que foi acordada."
                    ),
                    tarefa_id=proxima_id,
                    mutex_id=mutex_id,
                )
            )
        return eventos

    def _encerrar_tarefa(
        self, tarefa: TCB, cpu: Processador, tick: int
    ) -> list[Evento]:
        """
        Conclui ``tarefa`` (fase 7): executa liberações de mutex ainda
        devidas, devolve os mutexes que ela detém (limpeza do SO — sem
        isso, tarefas na fila ficariam bloqueadas para sempre) e emite
        o ``EventoTermino``.
        """
        eventos: list[Evento] = []

        # Ações remanescentes já devidas: só liberações fazem sentido
        # aqui (um ML/IO no instante do término não tem o que executar).
        for acao in tarefa.acoes_devidas():
            tarefa.consumir_acao()
            if acao.tipo == TipoAcao.MUTEX_UNLOCK:
                eventos.extend(self._liberar_mutex(tarefa, acao.mutex_id, tick + 1))

        # Limpeza: mutexes ainda possuídos são liberados pelo "SO".
        for mutex_id in list(tarefa.mutexes_possuidos):
            eventos.extend(self._liberar_mutex(tarefa, mutex_id, tick + 1))

        tarefa.marcar_terminada(tick + 1)
        eventos.append(
            EventoTermino(
                tick=tick + 1,
                descricao=f"Tarefa {tarefa.id} terminou.",
                tarefa_id=tarefa.id,
                processador_id=cpu.id,
            )
        )
        cpu.tarefa_em_execucao = None
        # Mantém ``ligado`` neste tick; só desliga no próximo se não
        # houver prontas. O término é uma ativação do escalonador.
        self._forcar_ativacao = True
        return eventos

    def _verificar_encerramento(self) -> list[Evento]:
        """
        Fecha a simulação quando nada mais pode progredir.

        Fim normal: todas TERMINADAS. Impasse: só restam suspensas sem
        IRQ futura e ao menos uma espera mutex (deadlock — objetivo 3
        do enunciado); tarefas suspensas manualmente também encerram o
        modo completo (comportamento do Projeto A).
        """
        eventos: list[Evento] = []
        tick_final = self.relogio.tick_atual()

        def inerte(t: TCB) -> bool:
            return t.terminou() or (
                t.estado == EstadoTarefa.SUSPENSA and t.tick_retorno_es is None
            )

        if not all(inerte(t) for t in self.tarefas):
            return eventos

        self._terminou = True
        travadas_por_mutex = [
            t for t in self.tarefas if t.mutex_esperando is not None
        ]
        if travadas_por_mutex:
            detalhes = ", ".join(
                f"t{t.id}→mutex{t.mutex_esperando}" for t in travadas_por_mutex
            )
            evt = EventoImpasse(
                tick=tick_final,
                descricao=(
                    f"IMPASSE detectado: nenhuma tarefa pode progredir "
                    f"({detalhes}). Simulação encerrada."
                ),
            )
            eventos.append(evt)
            self.eventos.append(evt)
            logger.warning(evt.descricao)

        # Snapshot final para inspeção.
        if self.historico.buscar(tick_final) is None:
            self.historico.registrar(
                Snapshot.capturar(
                    tick=tick_final,
                    tarefas=self.tarefas,
                    processadores=self.processadores,
                    eventos=self.eventos,
                    mutexes=self.mutexes,
                )
            )
        return eventos

    def executar_ate_terminar(self, limite_ticks: int = 100_000) -> int:
        """
        Roda o simulador até todas as tarefas terminarem.

        ``limite_ticks`` evita loops infinitos por bug. Retorna o tick
        final.
        """
        ticks_executados = 0
        while not self._terminou and ticks_executados < limite_ticks:
            self.avancar_um_tick()
            ticks_executados += 1
        if not self._terminou:
            logger.warning(
                "Simulador atingiu o limite de %d ticks sem encerrar.",
                limite_ticks,
            )
        return self.relogio.tick_atual()

    # ------------------------------------------------------------------
    # Histórico (avançar/retroceder)
    # ------------------------------------------------------------------
    def retroceder_para(self, tick_alvo: int) -> bool:
        """
        Restaura o estado capturado em ``tick_alvo``.

        Retorna ``True`` se conseguiu, ``False`` se não há snapshot
        para esse tick. Snapshots posteriores ao alvo são descartados
        (req. 3.4: o usuário pode reeditar e seguir um caminho novo).
        """
        snap = self.historico.buscar(tick_alvo)
        if snap is None:
            return False
        snap.restaurar_em(
            self.tarefas, self.processadores, self.eventos, self.mutexes
        )
        self.relogio.retroceder(tick_alvo)
        # Mantém o próprio snapshot (será regravado se avançar de novo,
        # mas só se ainda não existir).
        self.historico.descartar_apos(tick_alvo)
        self._terminou = False
        self._forcar_ativacao = True
        return True

    def reiniciar(self) -> None:
        """
        Volta a simulação ao tick 0 com a configuração original.

        Faz isso reconstruindo as listas a partir da configuração e
        zerando o histórico.
        """
        self.relogio = RelogioGlobal()
        self.tarefas = [t.clonar() for t in self.configuracao.tarefas]
        self.processadores = [
            Processador(id=i) for i in range(self.configuracao.qtde_cpus)
        ]
        self.eventos = []
        self.mutexes = {}
        self.historico.limpar()
        self._terminou = False
        self._forcar_ativacao = True

    # ------------------------------------------------------------------
    # Edição de TCB em tempo de execução (req. 3.4)
    # ------------------------------------------------------------------
    def aplicar_edicao_tcb(
        self,
        tarefa_id: int,
        *,
        novo_estado: Optional[EstadoTarefa] = None,
        nova_prioridade_estatica: Optional[int] = None,
        novo_tempo_restante: Optional[int] = None,
    ) -> None:
        """
        Aplica edição manual a um TCB e invalida snapshots futuros.

        Após editar, "a história mudou" — o usuário pode continuar
        avançando e novos snapshots refletirão a alteração.
        """
        alvo = next((t for t in self.tarefas if t.id == tarefa_id), None)
        if alvo is None:
            raise ValueError(f"Tarefa {tarefa_id} não encontrada.")

        if novo_estado is not None:
            alvo.estado = novo_estado
            if novo_estado == EstadoTarefa.TERMINADA:
                alvo.instante_termino = self.tick_atual()
            elif novo_estado == EstadoTarefa.PRONTA:
                # Garante que se for re-pronta, possa receber CPU. Se
                # estava suspensa (E/S ou mutex), o usuário decidiu
                # "acordá-la na marra": fechamos a janela de suspensão
                # e a retiramos das filas de mutex.
                alvo.processador_atual = None
                if alvo.historico_suspensao and alvo.historico_suspensao[-1][1] is None:
                    ini, _f, motivo = alvo.historico_suspensao[-1]
                    alvo.historico_suspensao[-1] = (ini, self.tick_atual(), motivo)
                alvo.motivo_suspensao = None
                alvo.tick_retorno_es = None
                if alvo.mutex_esperando is not None:
                    m = self.mutexes.get(alvo.mutex_esperando)
                    if m is not None and tarefa_id in m.fila_espera:
                        m.fila_espera.remove(tarefa_id)
                    alvo.mutex_esperando = None
        if nova_prioridade_estatica is not None:
            alvo.prioridade_estatica = nova_prioridade_estatica
            alvo.prioridade_dinamica = nova_prioridade_estatica
        if novo_tempo_restante is not None:
            if novo_tempo_restante < 0:
                raise ValueError("tempo_restante não pode ser negativo.")
            alvo.tempo_restante = novo_tempo_restante

        # Invalida histórico futuro: como a edição é aplicada no tick
        # atual, descartamos snapshots de ticks > atual (e o próprio,
        # pois ele foi tirado *antes* da edição e está obsoleto).
        self.historico.descartar_apos(self.tick_atual() - 1)
        self._terminou = False
        self._forcar_ativacao = True
