"""
Módulo ``evento``: eventos da simulação para o log e o Gantt.

Cada evento é uma ocorrência discreta no tempo (chegada, término,
sorteio de desempate, etc.). A subclasse define o **símbolo gráfico**
que será desenhado pelo ``PainelGantt`` (requisito geral 3 e 2.2 do
Projeto A: símbolos distintos para diferentes tipos de evento).

Por que classes em vez de tuplas? Para permitir polimorfismo no
desenho — o ``PainelGantt`` chama ``evento.desenhar(canvas, x, y)`` e
cada subclasse sabe como se renderizar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Evento:
    """
    Evento base. Todos têm ``tick`` e ``descricao``.

    Subclasses devem sobrescrever ``simbolo`` (texto curto para a
    legenda) e ``cor`` (cor padrão no Gantt).
    """

    tick: int
    descricao: str
    tarefa_id: Optional[int] = None
    processador_id: Optional[int] = None

    # Atributos de classe sobrescritos pelas subclasses para o desenho.
    simbolo: str = "•"
    cor: str = "000000"

    def __str__(self) -> str:
        partes = [f"t={self.tick}", type(self).__name__, self.descricao]
        if self.tarefa_id is not None:
            partes.append(f"tarefa={self.tarefa_id}")
        if self.processador_id is not None:
            partes.append(f"cpu={self.processador_id}")
        return " | ".join(partes)


@dataclass
class EventoChegada(Evento):
    """
    Tarefa entrou no sistema (NOVA → PRONTA).

    Desenhado como seta verde para baixo (▼) no eixo X, exatamente
    no ``instante_ingresso`` da tarefa (requisito 2.2).
    """

    simbolo: str = "▼"
    cor: str = "1FAA59"  # verde


@dataclass
class EventoTermino(Evento):
    """
    Tarefa concluiu (TERMINADA).

    Desenhado como seta vermelha para cima (▲) ou X (requisito 2.2).
    """

    simbolo: str = "▲"
    cor: str = "C0392B"  # vermelho


@dataclass
class EventoTrocaContexto(Evento):
    """
    Trocou a tarefa em uma CPU (preempção).

    No Gantt aparece como linha tracejada vertical entre as duas
    barras consecutivas. É registrado para auditoria mesmo que o
    desenho seja sutil.
    """

    simbolo: str = "│"
    cor: str = "808080"


@dataclass
class EventoSorteio(Evento):
    """
    Houve sorteio aleatório para desempate (requisito 4.3).

    Desenhado como estrela ou ícone de dado. Importante: este evento
    deve ser **emitido pelo escalonador** sempre que recorrer ao
    sorteio, e o ``PainelGantt`` o renderiza para que o usuário note.
    """

    simbolo: str = "★"
    cor: str = "F39C12"  # laranja


@dataclass
class EventoProcessadorDesligado(Evento):
    """
    CPU foi desligada por falta de tarefa pronta (requisito 1.2).

    No Gantt: faixa horizontal hachurada cinza para a CPU naquele
    intervalo. Aqui apenas registra a transição.
    """

    simbolo: str = "▒"
    cor: str = "999999"


# ----------------------------------------------------------------------
# Projeto B: eventos de E/S e mutex
# ----------------------------------------------------------------------
@dataclass
class EventoInicioES(Evento):
    """
    Tarefa iniciou uma operação de E/S e foi suspensa (req. B-3).

    Gantt: círculo azul na faixa da tarefa no instante do início; a
    janela suspensa é preenchida com padrão quadriculado (req. B-3.8).
    """

    simbolo: str = "◈"
    cor: str = "1F6FEB"  # azul


@dataclass
class EventoFimES(Evento):
    """
    IRQ de fim de E/S: a operação terminou e a tarefa volta a PRONTA
    no instante imediatamente após o término (req. B-3.4).

    Gantt: raio/losango azul-claro na faixa da tarefa.
    """

    simbolo: str = "⚡"
    cor: str = "58A6FF"  # azul-claro


@dataclass
class EventoMutexLock(Evento):
    """
    Tarefa adquiriu um mutex (ML com mutex livre — req. B-2.2).

    Gantt: cadeado fechado (quadrado com contorno) na faixa da tarefa.
    ``mutex_id`` identifica o mutex envolvido.
    """

    simbolo: str = "🔒"
    cor: str = "8E44AD"  # roxo
    mutex_id: int = 0


@dataclass
class EventoMutexBloqueio(Evento):
    """
    Tarefa solicitou mutex ocupado e foi suspensa (req. B-2.7).

    Gantt: "X" roxo-escuro na faixa da tarefa; a janela suspensa usa
    padrão quadriculado distinto do de E/S (req. B-2.9).
    """

    simbolo: str = "⨂"
    cor: str = "5B2C6F"  # roxo-escuro
    mutex_id: int = 0


@dataclass
class EventoMutexUnlock(Evento):
    """
    Tarefa liberou um mutex (MU — req. B-2.3). Se havia fila, a posse
    passa à primeira tarefa, que é acordada.

    Gantt: cadeado aberto (quadrado vazado) na faixa da tarefa.
    """

    simbolo: str = "🔓"
    cor: str = "AF7AC5"  # lilás
    mutex_id: int = 0


@dataclass
class EventoImpasse(Evento):
    """
    Impasse (deadlock): nenhuma tarefa pode progredir — todas as não
    terminadas estão suspensas sem IRQ futura (espera circular de
    mutex, por exemplo). A simulação é encerrada e o usuário informado
    (objetivo 3 do enunciado: compreender impasses).
    """

    simbolo: str = "✖"
    cor: str = "B00020"  # vermelho-escuro
