"""
Módulo ``mutex``: exclusão mútua entre tarefas (Projeto B, req. 2).

Modelo clássico da disciplina (Maziero, Capítulo 12): um mutex tem no
máximo um **dono** por vez; tarefas que solicitam um mutex ocupado são
**suspensas** e entram em uma fila de espera. Quando o dono libera, a
posse passa imediatamente à primeira tarefa da fila (FIFO), que é
acordada (volta a PRONTA).

Guardamos apenas **ids de tarefa** (e não referências a TCB) para que
snapshots do histórico possam ser copiados/restaurados sem risco de
apontar para clones fora da lista oficial de tarefas.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Mutex:
    """
    Um mutex identificado por número.

    Atributos:
        id: Número do mutex (o ``xx`` de ``MLxx``/``MUxx``).
        dono: Id da tarefa que detém o mutex, ou ``None`` se livre.
        fila_espera: Ids das tarefas suspensas aguardando, em ordem de
            chegada (FIFO — a política estudada na disciplina).
    """

    id: int
    dono: Optional[int] = None
    fila_espera: list[int] = field(default_factory=list)

    def esta_livre(self) -> bool:
        """True se nenhuma tarefa detém o mutex."""
        return self.dono is None

    def adquirir(self, tarefa_id: int) -> bool:
        """
        Tenta adquirir o mutex para ``tarefa_id``.

        Retorna ``True`` se conseguiu (mutex livre ou já era o dono);
        ``False`` se o mutex está com outra tarefa — nesse caso a
        chamadora deve suspender a tarefa e chamá-la de volta via
        ``enfileirar``.
        """
        if self.dono is None or self.dono == tarefa_id:
            self.dono = tarefa_id
            return True
        return False

    def enfileirar(self, tarefa_id: int) -> None:
        """Coloca ``tarefa_id`` no fim da fila de espera (sem duplicar)."""
        if tarefa_id not in self.fila_espera:
            self.fila_espera.append(tarefa_id)

    def liberar(self, tarefa_id: int) -> Optional[int]:
        """
        Libera o mutex em nome de ``tarefa_id``.

        Se houver fila, a posse passa à primeira tarefa (retornada para
        que o simulador a acorde). Se a fila está vazia, o mutex fica
        livre e retorna ``None``. Liberação por quem não é dono é
        ignorada (retorna ``None``) — o simulador registra o evento
        para o usuário perceber o erro de configuração.
        """
        if self.dono != tarefa_id:
            return None
        if self.fila_espera:
            proxima = self.fila_espera.pop(0)
            self.dono = proxima
            return proxima
        self.dono = None
        return None

    def clonar(self) -> "Mutex":
        """Deep-copy para snapshots (avançar/retroceder)."""
        return copy.deepcopy(self)

    def __str__(self) -> str:
        dono = f"t{self.dono}" if self.dono is not None else "livre"
        fila = ",".join(f"t{i}" for i in self.fila_espera) or "—"
        return f"Mutex{self.id}({dono}, fila: {fila})"
