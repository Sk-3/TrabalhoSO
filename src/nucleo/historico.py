"""
Módulo ``historico``: gerência de snapshots para avançar/retroceder.

Atende ao requisito 1.5.2. Estratégia: o ``Simulador`` deposita um
``Snapshot`` no histórico antes de cada tick. Para retroceder, o
``Historico`` devolve o snapshot pedido e descarta os posteriores
(porque o usuário pode editar uma tarefa e a "história" muda — req. 3.4).

A estrutura é uma lista Python: índice = tick salvo. O custo de
deep-copy fica concentrado no ``Snapshot``.
"""

from __future__ import annotations

from typing import Optional

from ..modelo.snapshot import Snapshot


class Historico:
    """Lista ordenada de snapshots, indexada pelo tick capturado."""

    def __init__(self) -> None:
        """Começa sem nenhum snapshot registrado."""
        self._snapshots: list[Snapshot] = []

    def registrar(self, snapshot: Snapshot) -> None:
        """
        Acrescenta um snapshot ao final do histórico.

        Não tolera "salto" no tick — se o tick deste snapshot já existir
        ou for menor que o último, indica bug do simulador (não pode
        haver dois snapshots para o mesmo tick).
        """
        if self._snapshots and snapshot.tick <= self._snapshots[-1].tick:
            raise ValueError(
                f"Tentativa de registrar snapshot fora de ordem: "
                f"último tick={self._snapshots[-1].tick}, novo tick={snapshot.tick}."
            )
        self._snapshots.append(snapshot)

    def buscar(self, tick: int) -> Optional[Snapshot]:
        """Retorna o snapshot capturado em ``tick`` ou ``None``."""
        for s in self._snapshots:
            if s.tick == tick:
                return s
        return None

    def descartar_apos(self, tick: int) -> int:
        """
        Remove todos os snapshots com tick > ``tick``.

        Retorna a quantidade removida. Usado quando o usuário edita um
        TCB no meio da execução (req. 3.4): a história "futura" fica
        inválida.
        """
        antes = len(self._snapshots)
        self._snapshots = [s for s in self._snapshots if s.tick <= tick]
        return antes - len(self._snapshots)

    def ultimo(self) -> Optional[Snapshot]:
        """Último snapshot registrado, ou ``None`` se vazio."""
        return self._snapshots[-1] if self._snapshots else None

    def limpar(self) -> None:
        """Apaga tudo (usado em ``Reiniciar``)."""
        self._snapshots.clear()

    def __len__(self) -> int:
        return len(self._snapshots)

    def ticks_disponiveis(self) -> list[int]:
        """Lista os ticks com snapshot, em ordem crescente."""
        return [s.tick for s in self._snapshots]
