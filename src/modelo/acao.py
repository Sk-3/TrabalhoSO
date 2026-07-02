"""
Módulo ``acao``: ações de tarefa do Projeto B (E/S e mutex).

Cada tarefa pode declarar, no arquivo de configuração, ações que
acontecem em instantes **relativos ao início da tarefa** (reqs. B-2.4 e
B-3.3). Interpretamos esse relógio local como o tempo de CPU já
consumido pela tarefa: a ação de instante ``x`` dispara quando a tarefa
já executou exatamente ``x`` ticks. Isso é coerente com os itens B-2.6
e B-3.6: a ação só acontece enquanto a tarefa está de posse de uma CPU
— primeiro a tarefa (re)inicia a execução, e logo em seguida as ações
devidas são executadas, na ordem do arquivo (B-2.5 e B-3.5).

Formatos aceitos (case-insensitive):
    IO:xx-yy   operação de E/S no instante xx com duração yy (B-3.2)
    MLxx:00    solicita (lock) o mutex xx no instante 00     (B-2.2)
    MUxx:00    libera (unlock) o mutex xx no instante 00     (B-2.3)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class TipoAcao(Enum):
    """Tipos de ação suportados pelo Projeto B."""

    ES = "ES"                 # operação de entrada/saída
    MUTEX_LOCK = "MLOCK"      # solicitação de mutex
    MUTEX_UNLOCK = "MUNLOCK"  # liberação de mutex

    def __str__(self) -> str:
        return self.value


@dataclass
class AcaoTarefa:
    """
    Uma ação declarada na linha da tarefa.

    Atributos:
        tipo: ``TipoAcao`` da ação.
        instante: Instante relativo (ticks de CPU executados pela
            tarefa) em que a ação dispara.
        ordem: Posição da ação na linha do arquivo — usada para manter
            a ordem de execução quando várias ações compartilham o
            mesmo instante (reqs. B-2.5 e B-3.5).
        duracao: Duração da operação de E/S (>= 1, req. B-3.4).
            Ignorada para ações de mutex.
        mutex_id: Número do mutex para ML/MU. Ignorado para E/S.
        texto_original: Token bruto do arquivo, preservado para logs.
    """

    tipo: TipoAcao
    instante: int
    ordem: int
    duracao: int = 0
    mutex_id: int = 0
    texto_original: str = ""

    def __str__(self) -> str:
        if self.tipo == TipoAcao.ES:
            return f"IO:{self.instante}-{self.duracao}"
        prefixo = "ML" if self.tipo == TipoAcao.MUTEX_LOCK else "MU"
        return f"{prefixo}{self.mutex_id:02d}:{self.instante:02d}"


# Expressões dos três formatos. Aceitamos qualquer quantidade de
# dígitos (o enunciado exemplifica com dois, mas não limita).
_RE_ES = re.compile(r"^IO:(\d+)-(\d+)$", re.IGNORECASE)
_RE_ML = re.compile(r"^ML(\d+):(\d+)$", re.IGNORECASE)
_RE_MU = re.compile(r"^MU(\d+):(\d+)$", re.IGNORECASE)


def parsear_acao(token: str, ordem: int) -> AcaoTarefa:
    """
    Converte um token do arquivo (``IO:2-3``, ``ML01:04``, ``MU01:06``)
    em ``AcaoTarefa``.

    Levanta ``ValueError`` com mensagem em português quando o formato
    não é reconhecido ou os valores violam o enunciado (duração de E/S
    mínima de 1 — req. B-3.4).
    """
    limpo = token.strip()

    m = _RE_ES.match(limpo)
    if m:
        instante, duracao = int(m.group(1)), int(m.group(2))
        if duracao < 1:
            raise ValueError(
                f"Ação de E/S {limpo!r}: duração mínima é 1 (req. B-3.4)."
            )
        return AcaoTarefa(
            tipo=TipoAcao.ES, instante=instante, ordem=ordem,
            duracao=duracao, texto_original=limpo,
        )

    m = _RE_ML.match(limpo)
    if m:
        return AcaoTarefa(
            tipo=TipoAcao.MUTEX_LOCK, instante=int(m.group(2)), ordem=ordem,
            mutex_id=int(m.group(1)), texto_original=limpo,
        )

    m = _RE_MU.match(limpo)
    if m:
        return AcaoTarefa(
            tipo=TipoAcao.MUTEX_UNLOCK, instante=int(m.group(2)), ordem=ordem,
            mutex_id=int(m.group(1)), texto_original=limpo,
        )

    raise ValueError(
        f"Ação {limpo!r} não reconhecida. Formatos aceitos: "
        f"IO:xx-yy, MLxx:00, MUxx:00 (reqs. B-2.2, B-2.3 e B-3.2)."
    )
