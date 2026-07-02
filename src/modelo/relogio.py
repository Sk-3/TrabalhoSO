"""
Módulo ``relogio``: relógio global por ticks discretos.

Atende ao requisito 1.1 do Projeto A. Os ticks são números inteiros
não-negativos; cada chamada a ``avancar`` incrementa em 1. Suporta
``retroceder`` para um tick específico, exigência do requisito 1.5.2
combinado com o histórico de snapshots.
"""

from __future__ import annotations


class RelogioGlobal:
    """
    Relógio global do sistema.

    Mantém um contador inteiro de ticks. A unidade é abstrata — pode-se
    interpretá-la como qualquer fração de tempo física. O importante é
    que **todas** as decisões de escalonamento sejam tomadas em cima
    do mesmo tick, garantindo coerência.
    """

    def __init__(self, tick_inicial: int = 0) -> None:
        """
        Inicializa o relógio.

        Args:
            tick_inicial: Tick em que a simulação começa. Padrão 0,
                conforme convenção do livro (Tabela 6.1 começa em
                ``t=0``).
        """
        if tick_inicial < 0:
            raise ValueError("tick_inicial deve ser >= 0")
        self._tick: int = tick_inicial

    def tick_atual(self) -> int:
        """Retorna o tick corrente."""
        return self._tick

    def avancar(self) -> int:
        """Avança o relógio em 1 unidade e retorna o novo valor."""
        self._tick += 1
        return self._tick

    def retroceder(self, para_tick: int) -> None:
        """
        Move o relógio para um tick passado.

        Não permite avançar com este método (apenas ``avancar`` faz
        isso) para evitar inconsistências entre o relógio e os
        snapshots.
        """
        if para_tick < 0:
            raise ValueError("para_tick deve ser >= 0")
        if para_tick > self._tick:
            raise ValueError(
                f"retroceder só anda para trás (atual={self._tick}, "
                f"pedido={para_tick})"
            )
        self._tick = para_tick

    def __str__(self) -> str:
        return f"t={self._tick}"
