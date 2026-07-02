"""
Módulo ``exportador_imagem``: gera um arquivo SVG do gráfico de Gantt.

Atende ao requisito 2.4 do Projeto A. Como não podemos depender de
Pillow ou Ghostscript, escrevemos o XML SVG manualmente — todas as
coordenadas já estão calculadas pelo motor de simulação.

Por que SVG e não PNG/JPG? Porque é texto, escalável, abre em qualquer
navegador e atende perfeitamente o enunciado ("JPG, PNG, SVG, etc.").
"""

from __future__ import annotations

import xml.sax.saxutils as _xml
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

# Cor da suspensão por mutex (req. B-2.9) — a suspensão por E/S usa o
# quadriculado na própria cor da tarefa.
COR_SUSP_MUTEX = "#5B2C6F"


class ExportadorSVG:
    """
    Gera um arquivo SVG representando o estado final do Gantt.

    Layout:
      - Margem esquerda para rótulos das tarefas e CPUs.
      - Margem inferior para o eixo do tempo.
      - Margem direita para a legenda.

    O traçado replica o estilo Maziero (seção 6.4 do livro).
    """

    LARGURA_TICK = 32
    ALTURA_FAIXA = 36
    MARGEM_ESQ = 80
    MARGEM_TOPO = 30
    MARGEM_INF = 60
    LARGURA_LEGENDA = 220
    FONTE_FAMILIA = "Arial, Helvetica, sans-serif"

    def __init__(
        self,
        tarefas: Iterable[TCB],
        processadores: Iterable[Processador],
        eventos: Iterable[Evento],
        tick_final: int,
    ) -> None:
        """Recebe o estado final da simulação a ser desenhado."""
        self._tarefas = sorted(tarefas, key=lambda t: t.id)
        self._processadores = sorted(processadores, key=lambda p: p.id)
        self._eventos = list(eventos)
        self._tick_final = max(1, tick_final)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------
    def salvar(self, caminho: str) -> None:
        """Escreve o SVG no caminho fornecido (UTF-8)."""
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(self.serializar())

    def serializar(self) -> str:
        """Retorna o XML SVG como string."""
        n_tarefas = len(self._tarefas)
        n_cpus = len(self._processadores)
        # Eixo Y em ordem decrescente (req. 2.5): t1 embaixo, tn em cima.
        # Track 0 = t com maior id (mais alto), track n-1 = menor id (mais baixo).
        # Aqui calculamos a coordenada Y para cada tarefa.
        altura_corpo = (n_tarefas + n_cpus) * self.ALTURA_FAIXA + 10
        largura_corpo = self._tick_final * self.LARGURA_TICK
        largura_total = self.MARGEM_ESQ + largura_corpo + self.LARGURA_LEGENDA + 20
        altura_total = self.MARGEM_TOPO + altura_corpo + self.MARGEM_INF

        partes: list[str] = []
        partes.append(
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{largura_total}" height="{altura_total}" '
            f'viewBox="0 0 {largura_total} {altura_total}" '
            f'font-family="{self.FONTE_FAMILIA}" font-size="12">\n'
        )
        # Fundo branco.
        partes.append(
            f'<rect x="0" y="0" width="{largura_total}" height="{altura_total}" '
            f'fill="white"/>\n'
        )
        partes.append(self._desenhar_grade(largura_corpo, altura_corpo, n_tarefas, n_cpus))
        partes.append(self._desenhar_eixos(largura_corpo, altura_corpo, n_tarefas, n_cpus))
        partes.append(self._desenhar_faixas_tarefas(n_tarefas))
        partes.append(self._desenhar_faixas_cpus(n_tarefas, n_cpus))
        partes.append(self._desenhar_eventos(n_tarefas, n_cpus))
        partes.append(self._desenhar_legenda(largura_corpo))
        partes.append("</svg>\n")
        return "".join(partes)

    # ------------------------------------------------------------------
    # Helpers internos de coordenada
    # ------------------------------------------------------------------
    def _x_de_tick(self, tick: int) -> int:
        return self.MARGEM_ESQ + tick * self.LARGURA_TICK

    def _y_da_tarefa(self, tarefa: TCB, n_tarefas: int) -> int:
        # Tarefas ordenadas por id crescente; queremos id menor embaixo.
        # idx do menor id = 0, do maior = n-1.
        ordenadas = sorted(self._tarefas, key=lambda t: t.id)
        idx_crescente = ordenadas.index(tarefa)
        # Inverte para "id menor embaixo".
        idx_invertido = n_tarefas - 1 - idx_crescente
        return self.MARGEM_TOPO + idx_invertido * self.ALTURA_FAIXA

    def _y_da_cpu(self, cpu: Processador, n_tarefas: int) -> int:
        ordenadas = sorted(self._processadores, key=lambda p: p.id)
        idx = ordenadas.index(cpu)
        return self.MARGEM_TOPO + (n_tarefas + idx) * self.ALTURA_FAIXA

    # ------------------------------------------------------------------
    # Blocos de desenho
    # ------------------------------------------------------------------
    def _desenhar_grade(
        self, largura_corpo: int, altura_corpo: int, n_tarefas: int, n_cpus: int
    ) -> str:
        ymin = self.MARGEM_TOPO
        ymax = self.MARGEM_TOPO + (n_tarefas + n_cpus) * self.ALTURA_FAIXA
        out: list[str] = []
        for tick in range(self._tick_final + 1):
            x = self._x_de_tick(tick)
            out.append(
                f'<line x1="{x}" y1="{ymin}" x2="{x}" y2="{ymax}" '
                f'stroke="#DDDDDD" stroke-dasharray="2,3"/>\n'
            )
        return "".join(out)

    def _desenhar_eixos(
        self, largura_corpo: int, altura_corpo: int, n_tarefas: int, n_cpus: int
    ) -> str:
        out: list[str] = []
        # Eixo X (na borda inferior das CPUs).
        y_eixo_x = self.MARGEM_TOPO + (n_tarefas + n_cpus) * self.ALTURA_FAIXA
        x0 = self.MARGEM_ESQ
        x1 = x0 + self._tick_final * self.LARGURA_TICK
        out.append(
            f'<line x1="{x0}" y1="{y_eixo_x}" x2="{x1}" y2="{y_eixo_x}" '
            f'stroke="black" stroke-width="1.5"/>\n'
        )
        # Rótulos de tick.
        for tick in range(self._tick_final + 1):
            x = self._x_de_tick(tick)
            out.append(
                f'<text x="{x}" y="{y_eixo_x + 14}" text-anchor="middle" '
                f'fill="#333">{tick}</text>\n'
            )
        out.append(
            f'<text x="{(x0 + x1) // 2}" y="{y_eixo_x + 38}" '
            f'text-anchor="middle" fill="#222" font-weight="bold">'
            f'tempo (ticks)</text>\n'
        )
        # Eixo Y.
        out.append(
            f'<line x1="{self.MARGEM_ESQ}" y1="{self.MARGEM_TOPO}" '
            f'x2="{self.MARGEM_ESQ}" y2="{y_eixo_x}" '
            f'stroke="black" stroke-width="1.5"/>\n'
        )
        return "".join(out)

    def _desenhar_faixas_tarefas(self, n_tarefas: int) -> str:
        """
        Para cada tarefa, desenha:
          - rótulo no eixo Y;
          - retângulos preenchidos para os intervalos em CPU;
          - retângulos com borda apenas para os intervalos em PRONTA.
        """
        out: list[str] = []
        for tarefa in self._tarefas:
            y = self._y_da_tarefa(tarefa, n_tarefas)
            # Rótulo.
            out.append(
                f'<text x="{self.MARGEM_ESQ - 8}" y="{y + self.ALTURA_FAIXA // 2 + 4}" '
                f'text-anchor="end" font-weight="bold">t{tarefa.id}</text>\n'
            )

            # Faixa "pronta esperando": do instante_ingresso até o término
            # (ou até tick_final), pinta uma linha de fundo bem clara.
            x_ini_pronta = self._x_de_tick(tarefa.instante_ingresso)
            x_fim_pronta = self._x_de_tick(
                tarefa.instante_termino if tarefa.instante_termino is not None else self._tick_final
            )
            if x_fim_pronta > x_ini_pronta:
                out.append(
                    f'<rect x="{x_ini_pronta}" y="{y + 4}" '
                    f'width="{x_fim_pronta - x_ini_pronta}" '
                    f'height="{self.ALTURA_FAIXA - 8}" '
                    f'fill="none" stroke="{com_hash(tarefa.cor)}" '
                    f'stroke-dasharray="3,2" stroke-width="1"/>\n'
                )
            # Janelas de suspensão (Projeto B, reqs. B-2.9 e B-3.8):
            # quadriculado na cor da tarefa para E/S; quadriculado
            # roxo para mutex. Os patterns são definidos uma vez em
            # ``_desenhar_faixas_cpus`` (bloco <defs>).
            for ini, fim, motivo in tarefa.historico_suspensao:
                fim_efetivo = fim if fim is not None else self._tick_final
                xa = self._x_de_tick(ini)
                xb = self._x_de_tick(fim_efetivo)
                if xb <= xa:
                    continue
                if motivo == "MUTEX":
                    preenchimento = "url(#quad_mutex)"
                    contorno = COR_SUSP_MUTEX
                else:  # "ES"
                    preenchimento = "url(#quad_es)"
                    contorno = com_hash(tarefa.cor)
                out.append(
                    f'<rect x="{xa}" y="{y + 4}" width="{xb - xa}" '
                    f'height="{self.ALTURA_FAIXA - 8}" '
                    f'fill="{preenchimento}" stroke="{contorno}" '
                    f'stroke-width="1"/>\n'
                )

            # Execução: cada faixa contígua do histórico.
            cor_borda = com_hash(escurecer_hex(tarefa.cor, 0.55))
            for ini, fim, cpu_id in tarefa.historico_execucao:
                x_ini = self._x_de_tick(ini)
                x_fim = self._x_de_tick(fim)
                largura = x_fim - x_ini
                out.append(
                    f'<rect x="{x_ini}" y="{y + 4}" width="{largura}" '
                    f'height="{self.ALTURA_FAIXA - 8}" '
                    f'fill="{com_hash(tarefa.cor)}" '
                    f'stroke="{cor_borda}" stroke-width="1.5"/>\n'
                )
                # Rótulo CPU dentro do retângulo.
                cor_txt = com_hash(contraste_texto(tarefa.cor))
                out.append(
                    f'<text x="{x_ini + largura // 2}" '
                    f'y="{y + self.ALTURA_FAIXA // 2 + 4}" '
                    f'text-anchor="middle" fill="{cor_txt}" '
                    f'font-size="11">CPU{cpu_id}</text>\n'
                )
        return "".join(out)

    def _desenhar_faixas_cpus(self, n_tarefas: int, n_cpus: int) -> str:
        """
        Faixa por CPU mostrando os intervalos em que esteve desligada
        (hachura cinza). Requisito 1.2.
        """
        out: list[str] = []
        for cpu in self._processadores:
            y = self._y_da_cpu(cpu, n_tarefas)
            out.append(
                f'<text x="{self.MARGEM_ESQ - 8}" y="{y + self.ALTURA_FAIXA // 2 + 4}" '
                f'text-anchor="end" font-weight="bold" fill="#444">CPU{cpu.id}</text>\n'
            )
            # Reconstrói intervalos a partir do histórico_estado.
            intervalos = self._intervalos_desligados(cpu)
            for ini, fim in intervalos:
                x_ini = self._x_de_tick(ini)
                x_fim = self._x_de_tick(fim)
                if x_fim <= x_ini:
                    continue
                # Hachura: usamos pattern SVG inline.
                out.append(
                    f'<rect x="{x_ini}" y="{y + 6}" width="{x_fim - x_ini}" '
                    f'height="{self.ALTURA_FAIXA - 12}" '
                    f'fill="url(#hatch_off)"/>\n'
                )
            # Faixas executando (linha colorida fininha).
            for ini, fim, tid in self._intervalos_executando(cpu):
                x_ini = self._x_de_tick(ini)
                x_fim = self._x_de_tick(fim)
                tarefa = next((t for t in self._tarefas if t.id == tid), None)
                cor = com_hash(tarefa.cor) if tarefa else "#444"
                out.append(
                    f'<rect x="{x_ini}" y="{y + 12}" '
                    f'width="{x_fim - x_ini}" height="{self.ALTURA_FAIXA - 24}" '
                    f'fill="{cor}"/>\n'
                )
        # Define os patterns uma única vez: hachura da CPU desligada,
        # quadriculado azul-acinzentado da suspensão por E/S e
        # quadriculado roxo da suspensão por mutex (reqs. B-2.9/B-3.8).
        defs = (
            '<defs>'
            '<pattern id="hatch_off" patternUnits="userSpaceOnUse" '
            'width="6" height="6">'
            '<rect width="6" height="6" fill="#EEEEEE"/>'
            '<path d="M0,6 L6,0" stroke="#999" stroke-width="1"/>'
            '</pattern>'
            '<pattern id="quad_es" patternUnits="userSpaceOnUse" '
            'width="8" height="8">'
            '<rect width="8" height="8" fill="#FFFFFF"/>'
            '<rect width="4" height="4" fill="#9DBEDD"/>'
            '<rect x="4" y="4" width="4" height="4" fill="#9DBEDD"/>'
            '</pattern>'
            '<pattern id="quad_mutex" patternUnits="userSpaceOnUse" '
            'width="8" height="8">'
            '<rect width="8" height="8" fill="#FFFFFF"/>'
            f'<rect width="4" height="4" fill="{COR_SUSP_MUTEX}"/>'
            f'<rect x="4" y="4" width="4" height="4" fill="{COR_SUSP_MUTEX}"/>'
            '</pattern>'
            '</defs>\n'
        )
        return defs + "".join(out)

    def _intervalos_desligados(self, cpu: Processador) -> list[tuple[int, int]]:
        """Compõe pares (ini, fim) em que ``cpu`` ficou desligada."""
        eventos = sorted(cpu.historico_estado, key=lambda e: e[0])
        intervalos: list[tuple[int, int]] = []
        atual_inicio: int | None = None
        for tick, status, _tid in eventos:
            if status == "desligado" and atual_inicio is None:
                atual_inicio = tick
            elif status != "desligado" and atual_inicio is not None:
                intervalos.append((atual_inicio, tick))
                atual_inicio = None
        if atual_inicio is not None:
            intervalos.append((atual_inicio, self._tick_final))
        return intervalos

    def _intervalos_executando(self, cpu: Processador) -> list[tuple[int, int, int]]:
        """Pares (ini, fim, task_id) em que a CPU rodou cada tarefa."""
        eventos = sorted(cpu.historico_estado, key=lambda e: e[0])
        intervalos: list[tuple[int, int, int]] = []
        atual: tuple[int, int] | None = None  # (ini, task_id)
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

    def _desenhar_eventos(self, n_tarefas: int, n_cpus: int) -> str:
        """
        Desenha símbolos de chegada (▼), término (▲) e sorteio (★).
        """
        y_eixo_x = self.MARGEM_TOPO + (n_tarefas + n_cpus) * self.ALTURA_FAIXA
        out: list[str] = []
        for evt in self._eventos:
            x = self._x_de_tick(evt.tick)
            if isinstance(evt, EventoChegada):
                # Triângulo verde ▼ pendurado um pouco acima do eixo.
                cor = com_hash(evt.cor)
                out.append(
                    f'<polygon points="{x-5},{y_eixo_x-12} {x+5},{y_eixo_x-12} {x},{y_eixo_x-2}" '
                    f'fill="{cor}" stroke="#000" stroke-width="0.5"/>\n'
                )
                out.append(
                    f'<text x="{x+7}" y="{y_eixo_x-4}" font-size="9" '
                    f'fill="{cor}">t{evt.tarefa_id}</text>\n'
                )
            elif isinstance(evt, EventoTermino):
                # Triângulo vermelho ▲ logo acima do eixo.
                cor = com_hash(evt.cor)
                out.append(
                    f'<polygon points="{x-5},{y_eixo_x-2} {x+5},{y_eixo_x-2} {x},{y_eixo_x-12}" '
                    f'fill="{cor}" stroke="#000" stroke-width="0.5"/>\n'
                )
            elif isinstance(evt, EventoSorteio):
                # Estrela amarela na faixa da tarefa escolhida.
                cor = com_hash(evt.cor)
                # Encontrar a tarefa para colocar a estrela na faixa dela.
                tarefa = next(
                    (t for t in self._tarefas if t.id == evt.tarefa_id), None
                )
                if tarefa is not None:
                    y = self._y_da_tarefa(tarefa, n_tarefas) + 6
                    out.append(self._estrela(x, y + 8, cor))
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
                tarefa = next(
                    (t for t in self._tarefas if t.id == evt.tarefa_id), None
                )
                if tarefa is not None:
                    y = self._y_da_tarefa(tarefa, n_tarefas)
                    out.append(self._simbolo_acao(evt, x, y))
            elif isinstance(evt, EventoImpasse):
                y_meio = self.MARGEM_TOPO + (
                    (n_tarefas + n_cpus) * self.ALTURA_FAIXA
                ) // 2
                out.append(
                    f'<text x="{x + 6}" y="{y_meio}" fill="{com_hash(evt.cor)}" '
                    f'font-weight="bold">✖ IMPASSE</text>\n'
                )
        return "".join(out)

    @staticmethod
    def _simbolo_acao(evt: Evento, x: int, y_faixa: int) -> str:
        """
        Marcador SVG de uma ação de E/S/mutex (mesmas formas do Canvas):
        losango cheio/vazado (E/S início/IRQ), quadrado cheio/vazado
        (mutex lock/unlock) e "X" (bloqueio em mutex).
        """
        cor = com_hash(evt.cor)
        cy = y_faixa + 9
        r = 5
        if isinstance(evt, EventoInicioES):
            return (
                f'<polygon points="{x},{cy-r} {x+r},{cy} {x},{cy+r} {x-r},{cy}" '
                f'fill="{cor}" stroke="#000" stroke-width="0.5"/>\n'
            )
        if isinstance(evt, EventoFimES):
            return (
                f'<polygon points="{x},{cy-r} {x+r},{cy} {x},{cy+r} {x-r},{cy}" '
                f'fill="white" stroke="{cor}" stroke-width="2"/>\n'
            )
        if isinstance(evt, EventoMutexLock):
            return (
                f'<rect x="{x-r}" y="{cy-r}" width="{2*r}" height="{2*r}" '
                f'fill="{cor}" stroke="#000" stroke-width="0.5"/>\n'
            )
        if isinstance(evt, EventoMutexUnlock):
            return (
                f'<rect x="{x-r}" y="{cy-r}" width="{2*r}" height="{2*r}" '
                f'fill="white" stroke="{cor}" stroke-width="2"/>\n'
            )
        # EventoMutexBloqueio
        return (
            f'<line x1="{x-r}" y1="{cy-r}" x2="{x+r}" y2="{cy+r}" '
            f'stroke="{cor}" stroke-width="2"/>\n'
            f'<line x1="{x-r}" y1="{cy+r}" x2="{x+r}" y2="{cy-r}" '
            f'stroke="{cor}" stroke-width="2"/>\n'
        )

    @staticmethod
    def _estrela(cx: int, cy: int, cor: str) -> str:
        """Polígono de 5 pontas centrado em (cx, cy)."""
        # Pontos canônicos de uma estrela de 5 pontas.
        import math

        pts: list[str] = []
        for i in range(10):
            angulo = -math.pi / 2 + i * math.pi / 5
            r = 7 if i % 2 == 0 else 3
            px = cx + r * math.cos(angulo)
            py = cy + r * math.sin(angulo)
            pts.append(f"{px:.1f},{py:.1f}")
        return (
            f'<polygon points="{" ".join(pts)}" fill="{cor}" '
            f'stroke="#000" stroke-width="0.4"/>\n'
        )

    def _desenhar_legenda(self, largura_corpo: int) -> str:
        """Painel à direita explicando os símbolos."""
        x0 = self.MARGEM_ESQ + largura_corpo + 20
        y0 = self.MARGEM_TOPO
        itens = [
            ("Execução", "preenchido com cor da tarefa", "#3366CC"),
            ("Pronta", "borda tracejada (sem preenchimento)", None),
            ("Suspensa E/S", "quadriculado claro", "url(#quad_es)"),
            ("Suspensa mutex", "quadriculado roxo", "url(#quad_mutex)"),
            ("CPU desligada", "hachura cinza", "url(#hatch_off)"),
            ("Chegada (▼)", "verde no instante de ingresso", "#1FAA59"),
            ("Término (▲)", "vermelho no fim", "#C0392B"),
            ("Sorteio (★)", "estrela amarela", "#F39C12"),
            ("E/S início (◆)", "losango azul cheio", "#1F6FEB"),
            ("IRQ fim E/S (◇)", "losango azul vazado", "#58A6FF"),
            ("Mutex lock (■)", "quadrado roxo cheio", "#8E44AD"),
            ("Mutex unlock (□)", "quadrado lilás vazado", "#AF7AC5"),
            ("Mutex bloqueio (✕)", "X roxo-escuro", "#5B2C6F"),
        ]
        out: list[str] = []
        out.append(
            f'<text x="{x0}" y="{y0 + 8}" font-weight="bold">Legenda</text>\n'
        )
        for i, (titulo, descr, cor) in enumerate(itens):
            yi = y0 + 28 + i * 26
            if cor is None:
                out.append(
                    f'<rect x="{x0}" y="{yi - 10}" width="20" height="14" '
                    f'fill="none" stroke="#666" stroke-dasharray="3,2"/>\n'
                )
            elif cor.startswith("url"):
                out.append(
                    f'<rect x="{x0}" y="{yi - 10}" width="20" height="14" '
                    f'fill="{cor}"/>\n'
                )
            else:
                out.append(
                    f'<rect x="{x0}" y="{yi - 10}" width="20" height="14" '
                    f'fill="{cor}"/>\n'
                )
            out.append(
                f'<text x="{x0 + 28}" y="{yi + 1}">'
                f'<tspan font-weight="bold">{_xml.escape(titulo)}:</tspan> '
                f'<tspan>{_xml.escape(descr)}</tspan></text>\n'
            )
        return "".join(out)
