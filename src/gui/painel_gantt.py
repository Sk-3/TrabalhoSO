"""
Módulo ``painel_gantt``: gráfico de Gantt em ``tkinter.Canvas``.

Estilo inspirado nas Figuras 6.2/6.4/6.5/6.6/6.7 do livro Maziero.
Atende aos requisitos 2.1 (cor por tarefa, vazio = pronta, preto =
suspensa), 2.2 (símbolos para chegada/término), 2.3 (atualização
incremental no modo passo-a-passo) e 2.5 (eixo Y decrescente por id).

Por que não usar matplotlib? Restrição do enunciado — só stdlib.
"""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Iterable

from ..modelo.evento import (
    Evento,
    EventoChegada,
    EventoFimES,
    EventoImpasse,
    EventoInicioES,
    EventoMutexBloqueio,
    EventoMutexLock,
    EventoMutexUnlock,
    EventoSorteio,
    EventoTermino,
)
from ..modelo.processador import Processador
from ..modelo.tcb import TCB
from ..utils.cores import com_hash, contraste_texto, escurecer_hex

# Cores fixas da suspensão por mutex (req. B-2.9: diferenciação gráfica
# entre suspensão por E/S — quadriculado na cor da tarefa — e por
# mutex — quadriculado roxo).
COR_SUSP_MUTEX = "#5B2C6F"


class PainelGantt(ttk.Frame):
    """
    Frame que contém um Canvas scrollável com o gráfico de Gantt.

    Métodos chave:
        atualizar(tarefas, processadores, eventos, tick): redesenha tudo.
    """

    LARGURA_TICK = 36
    ALTURA_FAIXA = 32
    MARGEM_ESQ = 70
    MARGEM_TOPO = 24
    MARGEM_INF = 50

    def __init__(self, pai: tk.Misc) -> None:
        """Cria o Canvas com barras de rolagem horizontal e vertical."""
        super().__init__(pai)
        self._canvas = tk.Canvas(self, bg="white", highlightthickness=1,
                                  highlightbackground="#888")
        self._scroll_h = ttk.Scrollbar(
            self, orient="horizontal", command=self._canvas.xview
        )
        self._scroll_v = ttk.Scrollbar(
            self, orient="vertical", command=self._canvas.yview
        )
        self._canvas.configure(
            xscrollcommand=self._scroll_h.set, yscrollcommand=self._scroll_v.set
        )

        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._scroll_v.grid(row=0, column=1, sticky="ns")
        self._scroll_h.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        # Estado do desenho corrente, útil para o exportador.
        self._tarefas: list[TCB] = []
        self._processadores: list[Processador] = []
        self._eventos: list[Evento] = []
        self._tick_final: int = 1

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------
    def atualizar(
        self,
        tarefas: Iterable[TCB],
        processadores: Iterable[Processador],
        eventos: Iterable[Evento],
        tick_atual: int,
    ) -> None:
        """Redesenha o Canvas com o estado fornecido."""
        self._tarefas = sorted(tarefas, key=lambda t: t.id)
        self._processadores = sorted(processadores, key=lambda p: p.id)
        self._eventos = list(eventos)
        self._tick_final = max(1, tick_atual)
        self._desenhar()

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------
    def _desenhar(self) -> None:
        c = self._canvas
        c.delete("all")
        n_t = len(self._tarefas)
        n_c = len(self._processadores)
        if n_t == 0 or n_c == 0:
            return

        largura = self.MARGEM_ESQ + self._tick_final * self.LARGURA_TICK + 30
        altura = self.MARGEM_TOPO + (n_t + n_c) * self.ALTURA_FAIXA + self.MARGEM_INF
        c.configure(scrollregion=(0, 0, largura, altura))

        self._desenhar_grade(n_t, n_c)
        self._desenhar_eixo(n_t, n_c)
        self._desenhar_tarefas(n_t)
        self._desenhar_cpus(n_t, n_c)
        self._desenhar_eventos(n_t, n_c)

    def _x_de_tick(self, tick: int) -> int:
        return self.MARGEM_ESQ + tick * self.LARGURA_TICK

    def _y_da_tarefa(self, tarefa: TCB, n_t: int) -> int:
        idx = self._tarefas.index(tarefa)
        idx_invertido = n_t - 1 - idx
        return self.MARGEM_TOPO + idx_invertido * self.ALTURA_FAIXA

    def _y_da_cpu(self, cpu: Processador, n_t: int) -> int:
        idx = self._processadores.index(cpu)
        return self.MARGEM_TOPO + (n_t + idx) * self.ALTURA_FAIXA

    def _desenhar_grade(self, n_t: int, n_c: int) -> None:
        ymin = self.MARGEM_TOPO
        ymax = self.MARGEM_TOPO + (n_t + n_c) * self.ALTURA_FAIXA
        for tick in range(self._tick_final + 1):
            x = self._x_de_tick(tick)
            self._canvas.create_line(
                x, ymin, x, ymax, fill="#DDDDDD", dash=(2, 3)
            )

    def _desenhar_eixo(self, n_t: int, n_c: int) -> None:
        c = self._canvas
        y_eixo = self.MARGEM_TOPO + (n_t + n_c) * self.ALTURA_FAIXA
        x0 = self.MARGEM_ESQ
        x1 = x0 + self._tick_final * self.LARGURA_TICK
        c.create_line(x0, y_eixo, x1, y_eixo, fill="black", width=2)
        for tick in range(self._tick_final + 1):
            x = self._x_de_tick(tick)
            c.create_text(x, y_eixo + 12, text=str(tick), fill="#333")
        c.create_text(
            (x0 + x1) // 2, y_eixo + 32, text="tempo (ticks)", fill="#222",
            font=("Arial", 10, "bold"),
        )
        c.create_line(
            self.MARGEM_ESQ, self.MARGEM_TOPO,
            self.MARGEM_ESQ, y_eixo,
            fill="black", width=2,
        )

    def _desenhar_tarefas(self, n_t: int) -> None:
        c = self._canvas
        for tarefa in self._tarefas:
            y = self._y_da_tarefa(tarefa, n_t)
            c.create_text(
                self.MARGEM_ESQ - 8, y + self.ALTURA_FAIXA // 2,
                text=f"t{tarefa.id}", anchor="e",
                font=("Arial", 11, "bold"),
            )
            # Esboço da janela "pronta esperando".
            x_ini = self._x_de_tick(tarefa.instante_ingresso)
            x_fim = self._x_de_tick(
                tarefa.instante_termino if tarefa.instante_termino is not None
                else self._tick_final
            )
            if x_fim > x_ini:
                c.create_rectangle(
                    x_ini, y + 4, x_fim, y + self.ALTURA_FAIXA - 4,
                    outline=com_hash(tarefa.cor), dash=(3, 2), width=1,
                )

            # Faixas de execução.
            cor_borda = com_hash(escurecer_hex(tarefa.cor, 0.55))
            cor_fundo = com_hash(tarefa.cor)
            cor_texto = com_hash(contraste_texto(tarefa.cor))
            for ini, fim, cpu_id in tarefa.historico_execucao:
                xa = self._x_de_tick(ini)
                xb = self._x_de_tick(fim)
                c.create_rectangle(
                    xa, y + 4, xb, y + self.ALTURA_FAIXA - 4,
                    fill=cor_fundo, outline=cor_borda, width=2,
                )
                c.create_text(
                    (xa + xb) // 2, y + self.ALTURA_FAIXA // 2,
                    text=f"CPU{cpu_id}", fill=cor_texto,
                    font=("Arial", 9, "bold"),
                )

            # Janelas de suspensão (Projeto B): padrão quadriculado,
            # distinto entre E/S (cor da tarefa) e mutex (roxo) —
            # reqs. B-2.9 e B-3.8.
            for ini, fim, motivo in tarefa.historico_suspensao:
                fim_efetivo = fim if fim is not None else self._tick_final
                xa = self._x_de_tick(ini)
                xb = self._x_de_tick(fim_efetivo)
                if xb <= xa:
                    continue
                if motivo == "MUTEX":
                    cor_susp, contorno = COR_SUSP_MUTEX, COR_SUSP_MUTEX
                else:  # "ES"
                    cor_susp, contorno = cor_fundo, cor_borda
                c.create_rectangle(
                    xa, y + 4, xb, y + self.ALTURA_FAIXA - 4,
                    fill=cor_susp, outline=contorno,
                    stipple="gray50", width=1,
                )

            # Suspensa manualmente (edição do usuário, sem motivo
            # automático): preto sólido na posição corrente.
            from ..modelo.estado_tarefa import EstadoTarefa
            if (
                tarefa.estado == EstadoTarefa.SUSPENSA
                and tarefa.motivo_suspensao is None
            ):
                # Pinta da posição corrente até tick final.
                x_corrente = self._x_de_tick(self._tick_final - 1)
                c.create_rectangle(
                    x_corrente, y + 4, x_corrente + self.LARGURA_TICK,
                    y + self.ALTURA_FAIXA - 4,
                    fill="#000000", outline="#000",
                )

    def _desenhar_cpus(self, n_t: int, n_c: int) -> None:
        c = self._canvas
        for cpu in self._processadores:
            y = self._y_da_cpu(cpu, n_t)
            c.create_text(
                self.MARGEM_ESQ - 8, y + self.ALTURA_FAIXA // 2,
                text=f"CPU{cpu.id}", anchor="e", fill="#444",
                font=("Arial", 10, "bold"),
            )
            # Hachura nas faixas desligadas.
            for ini, fim in self._intervalos_desligados(cpu):
                xa = self._x_de_tick(ini)
                xb = self._x_de_tick(fim)
                c.create_rectangle(
                    xa, y + 6, xb, y + self.ALTURA_FAIXA - 6,
                    fill="#EEEEEE", outline="#999",
                    stipple="gray25",
                )
            # Linha de execução (cor da tarefa).
            for ini, fim, tid in self._intervalos_executando(cpu):
                tarefa = next((t for t in self._tarefas if t.id == tid), None)
                cor = com_hash(tarefa.cor) if tarefa else "#444"
                xa = self._x_de_tick(ini)
                xb = self._x_de_tick(fim)
                c.create_rectangle(
                    xa, y + 12, xb, y + self.ALTURA_FAIXA - 12,
                    fill=cor, outline="",
                )

    def _intervalos_desligados(self, cpu: Processador) -> list[tuple[int, int]]:
        eventos = sorted(cpu.historico_estado, key=lambda e: e[0])
        intervalos: list[tuple[int, int]] = []
        atual: int | None = None
        for tick, status, _tid in eventos:
            if status == "desligado" and atual is None:
                atual = tick
            elif status != "desligado" and atual is not None:
                intervalos.append((atual, tick))
                atual = None
        if atual is not None:
            intervalos.append((atual, self._tick_final))
        return intervalos

    def _intervalos_executando(self, cpu: Processador) -> list[tuple[int, int, int]]:
        eventos = sorted(cpu.historico_estado, key=lambda e: e[0])
        intervalos: list[tuple[int, int, int]] = []
        atual: tuple[int, int] | None = None
        for tick, status, tid in eventos:
            if status == "executando" and tid is not None:
                if atual is None or atual[1] != tid:
                    if atual is not None:
                        intervalos.append((atual[0], tick, atual[1]))
                    atual = (tick, tid)
            else:
                if atual is not None:
                    intervalos.append((atual[0], tick, atual[1]))
                    atual = None
        if atual is not None:
            intervalos.append((atual[0], self._tick_final, atual[1]))
        return intervalos

    def _desenhar_eventos(self, n_t: int, n_c: int) -> None:
        c = self._canvas
        y_eixo = self.MARGEM_TOPO + (n_t + n_c) * self.ALTURA_FAIXA
        for evt in self._eventos:
            x = self._x_de_tick(evt.tick)
            if isinstance(evt, EventoChegada):
                c.create_polygon(
                    x - 5, y_eixo - 12, x + 5, y_eixo - 12, x, y_eixo - 2,
                    fill=com_hash(evt.cor), outline="black",
                )
                c.create_text(
                    x + 8, y_eixo - 6, text=f"t{evt.tarefa_id}",
                    anchor="w", fill=com_hash(evt.cor),
                    font=("Arial", 8),
                )
            elif isinstance(evt, EventoTermino):
                c.create_polygon(
                    x - 5, y_eixo - 2, x + 5, y_eixo - 2, x, y_eixo - 12,
                    fill=com_hash(evt.cor), outline="black",
                )
            elif isinstance(evt, EventoSorteio):
                tarefa = next(
                    (t for t in self._tarefas if t.id == evt.tarefa_id), None
                )
                if tarefa is not None:
                    y = self._y_da_tarefa(tarefa, n_t) + 6
                    self._estrela(x, y + 8, com_hash(evt.cor))
            elif isinstance(
                evt,
                (
                    EventoInicioES,
                    EventoFimES,
                    EventoMutexLock,
                    EventoMutexBloqueio,
                    EventoMutexUnlock,
                ),
            ):
                # Símbolos do Projeto B, desenhados na faixa da tarefa
                # (reqs. B-2.8 e B-5.1).
                tarefa = next(
                    (t for t in self._tarefas if t.id == evt.tarefa_id), None
                )
                if tarefa is not None:
                    y = self._y_da_tarefa(tarefa, n_t)
                    self._simbolo_acao(evt, x, y)
            elif isinstance(evt, EventoImpasse):
                y_meio = self.MARGEM_TOPO + ((n_t + n_c) * self.ALTURA_FAIXA) // 2
                c.create_text(
                    x + 6, y_meio, text="✖ IMPASSE", anchor="w",
                    fill=com_hash(evt.cor), font=("Arial", 11, "bold"),
                )

    def _simbolo_acao(self, evt: Evento, x: int, y_faixa: int) -> None:
        """
        Desenha o marcador de uma ação de E/S/mutex na faixa da tarefa.

        Formas distintas por tipo (requisito geral 3: um elemento
        gráfico distinto para cada tipo de evento):
          - Início de E/S: losango azul preenchido.
          - IRQ (fim de E/S): losango azul-claro vazado.
          - Mutex adquirido: quadrado roxo preenchido ("cadeado").
          - Mutex liberado: quadrado lilás vazado.
          - Bloqueio em mutex: "X" roxo-escuro.
        """
        c = self._canvas
        cor = com_hash(evt.cor)
        cy = y_faixa + 9
        r = 5
        if isinstance(evt, EventoInicioES):
            c.create_polygon(
                x, cy - r, x + r, cy, x, cy + r, x - r, cy,
                fill=cor, outline="black",
            )
        elif isinstance(evt, EventoFimES):
            c.create_polygon(
                x, cy - r, x + r, cy, x, cy + r, x - r, cy,
                fill="white", outline=cor, width=2,
            )
        elif isinstance(evt, EventoMutexLock):
            c.create_rectangle(
                x - r, cy - r, x + r, cy + r, fill=cor, outline="black",
            )
        elif isinstance(evt, EventoMutexUnlock):
            c.create_rectangle(
                x - r, cy - r, x + r, cy + r,
                fill="white", outline=cor, width=2,
            )
        elif isinstance(evt, EventoMutexBloqueio):
            c.create_line(x - r, cy - r, x + r, cy + r, fill=cor, width=2)
            c.create_line(x - r, cy + r, x + r, cy - r, fill=cor, width=2)

    def _estrela(self, cx: int, cy: int, cor: str) -> None:
        pts: list[float] = []
        for i in range(10):
            angulo = -math.pi / 2 + i * math.pi / 5
            r = 7 if i % 2 == 0 else 3
            pts.append(cx + r * math.cos(angulo))
            pts.append(cy + r * math.sin(angulo))
        self._canvas.create_polygon(
            *pts, fill=cor, outline="black", width=1,
        )
