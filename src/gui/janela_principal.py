"""
Módulo ``janela_principal``: root Tkinter e layout geral.

Implementa o layout do enunciado (seção 8.1): Gantt à esquerda,
controle/tarefas à direita, legenda/log no rodapé.
"""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from ..escalonadores.registro import obter_escalonador
from ..io.parser_config import ErroConfiguracao, ParserConfiguracao
from ..modelo.evento import (
    Evento,
    EventoChegada,
    EventoSorteio,
    EventoTermino,
)
from ..nucleo.simulador import Simulador
from .dialogo_edicao import DialogoEdicao
from .exportador_imagem import ExportadorSVG
from .painel_controle import PainelControle
from .painel_gantt import PainelGantt
from .painel_tarefas import PainelTarefas

logger = logging.getLogger(__name__)


class JanelaPrincipal(tk.Tk):
    """
    Janela principal do simulador.

    Mantém uma referência ao ``Simulador`` corrente e propaga eventos
    de UI para ele, redesenhando os painéis a cada mudança de estado.
    """

    TITULO = "Simulador SO Multitarefa — Projetos A e B (Maziero)"

    def __init__(self) -> None:
        """Monta menus, layout e atalhos; inicia sem simulação carregada."""
        super().__init__()
        self.title(self.TITULO)
        self.geometry("1200x720")
        self.minsize(900, 560)

        self._simulador: Optional[Simulador] = None

        self._construir_menus()
        self._construir_layout()
        self._registrar_atalhos()

        self._painel_controle.atualizar_status(
            "Carregue um arquivo de configuração para começar."
        )

    # ------------------------------------------------------------------
    # Construção da interface
    # ------------------------------------------------------------------
    def _construir_menus(self) -> None:
        menubar = tk.Menu(self)
        m_arquivo = tk.Menu(menubar, tearoff=0)
        m_arquivo.add_command(
            label="Abrir configuração...", accelerator="Ctrl+O",
            command=self._abrir_arquivo,
        )
        m_arquivo.add_command(
            label="Exportar Gantt (SVG)...", accelerator="Ctrl+E",
            command=self._exportar_svg,
        )
        m_arquivo.add_separator()
        m_arquivo.add_command(label="Sair", command=self.destroy)
        menubar.add_cascade(label="Arquivo", menu=m_arquivo)

        m_ajuda = tk.Menu(menubar, tearoff=0)
        m_ajuda.add_command(label="Sobre...", command=self._mostrar_sobre)
        menubar.add_cascade(label="Ajuda", menu=m_ajuda)

        self.config(menu=menubar)

    def _construir_layout(self) -> None:
        # Layout principal: 2 colunas (Gantt | direita) + rodapé.
        principal = ttk.Frame(self, padding=4)
        principal.pack(fill="both", expand=True)

        principal.columnconfigure(0, weight=3)
        principal.columnconfigure(1, weight=1, minsize=320)
        principal.rowconfigure(0, weight=3)
        principal.rowconfigure(1, weight=1, minsize=120)

        # Gantt (col 0, row 0)
        self._painel_gantt = PainelGantt(principal)
        self._painel_gantt.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

        # Direita: controle (cima) + tarefas (baixo).
        direita = ttk.Frame(principal)
        direita.grid(row=0, column=1, sticky="nsew", padx=2, pady=2)
        direita.rowconfigure(1, weight=1)
        direita.columnconfigure(0, weight=1)

        self._painel_controle = PainelControle(
            direita,
            ao_avancar=self._avancar_um_tick,
            ao_retroceder=self._retroceder_um_tick,
            ao_executar_tudo=self._executar_tudo,
            ao_reiniciar=self._reiniciar,
            ao_exportar=self._exportar_svg,
            ao_abrir=self._abrir_arquivo,
        )
        self._painel_controle.grid(row=0, column=0, sticky="ew")

        self._painel_tarefas = PainelTarefas(
            direita, ao_editar=self._editar_tarefa
        )
        self._painel_tarefas.grid(row=1, column=0, sticky="nsew", pady=(8, 0))

        # Rodapé: legenda à esquerda, log à direita.
        rodape = ttk.Frame(principal)
        rodape.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=2, pady=2)
        rodape.columnconfigure(0, weight=1)
        rodape.columnconfigure(1, weight=2)
        rodape.rowconfigure(0, weight=1)

        self._construir_legenda(rodape)

        # Log de eventos.
        log_frame = ttk.LabelFrame(rodape, text="Log de eventos", padding=4)
        log_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)

        self._log_text = tk.Text(
            log_frame, height=6, wrap="none",
            font=("Courier New", 9), state="disabled",
        )
        self._log_text.grid(row=0, column=0, sticky="nsew")
        scroll_log = ttk.Scrollbar(
            log_frame, orient="vertical", command=self._log_text.yview
        )
        scroll_log.grid(row=0, column=1, sticky="ns")
        self._log_text.configure(yscrollcommand=scroll_log.set)

    def _construir_legenda(self, pai: tk.Widget) -> None:
        frm = ttk.LabelFrame(pai, text="Legenda", padding=6)
        frm.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        itens = [
            ("Execução", "preenchido com a cor da tarefa"),
            ("Pronta", "borda tracejada (sem preenchimento)"),
            ("Suspensa E/S", "quadriculado na cor da tarefa"),
            ("Suspensa mutex", "quadriculado roxo"),
            ("Suspensa manual", "preto sólido (edição do usuário)"),
            ("CPU desligada", "hachura cinza"),
            ("▼ Chegada", "verde no instante de ingresso"),
            ("▲ Término", "vermelho ao concluir"),
            ("★ Sorteio", "estrela: desempate aleatório"),
            ("◆ / ◇ E/S", "início da E/S / IRQ de término"),
            ("■ / □ Mutex", "adquirido / liberado"),
            ("✕ Mutex", "bloqueio: mutex ocupado"),
        ]
        # Duas colunas de pares (título, descrição) para caber no rodapé.
        metade = (len(itens) + 1) // 2
        for i, (titulo, descr) in enumerate(itens):
            linha, coluna_base = (i, 0) if i < metade else (i - metade, 2)
            ttk.Label(frm, text=titulo, font=("Arial", 9, "bold")).grid(
                row=linha, column=coluna_base, sticky="w", padx=(0, 6)
            )
            ttk.Label(frm, text=descr, font=("Arial", 9)).grid(
                row=linha, column=coluna_base + 1, sticky="w", padx=(0, 12)
            )

    def _registrar_atalhos(self) -> None:
        # Requisito 5: atalhos de teclado.
        self.bind("<Right>", lambda _e: self._avancar_um_tick())
        self.bind("<Left>", lambda _e: self._retroceder_um_tick())
        self.bind("<space>", lambda _e: self._executar_tudo())
        self.bind("<Control-o>", lambda _e: self._abrir_arquivo())
        self.bind("<Control-e>", lambda _e: self._exportar_svg())
        self.bind("<Control-O>", lambda _e: self._abrir_arquivo())
        self.bind("<Control-E>", lambda _e: self._exportar_svg())

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------
    def _abrir_arquivo(self) -> None:
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo de configuração",
            filetypes=[("Arquivos de texto", "*.txt"), ("Todos", "*.*")],
        )
        if not caminho:
            return
        try:
            cfg = ParserConfiguracao().carregar_arquivo(caminho)
            esc = obter_escalonador(cfg.algoritmo)
        except ErroConfiguracao as e:
            messagebox.showerror(
                "Erro de configuração", str(e), parent=self,
            )
            return
        except Exception as e:  # pragma: no cover - defensivo
            messagebox.showerror(
                "Falha ao carregar", f"{type(e).__name__}: {e}", parent=self,
            )
            return

        self._simulador = Simulador(cfg, esc)
        alpha_info = (
            f", alpha={cfg.alpha}" if esc.reavalia_somente_em_ativacao else ""
        )
        self._painel_controle.atualizar_status(
            f"Configuração: {cfg.algoritmo}, quantum={cfg.quantum}, "
            f"CPUs={cfg.qtde_cpus}{alpha_info}, tarefas={len(cfg.tarefas)}."
        )
        self._atualizar_paineis()

    def _avancar_um_tick(self) -> None:
        if self._simulador is None:
            return
        novos = self._simulador.avancar_um_tick()
        self._registrar_no_log(novos)
        self._atualizar_paineis()

    def _retroceder_um_tick(self) -> None:
        if self._simulador is None:
            return
        atual = self._simulador.tick_atual()
        if atual <= 0:
            self._painel_controle.atualizar_status("Já está no tick 0.")
            return
        ok = self._simulador.retroceder_para(atual - 1)
        if not ok:
            self._painel_controle.atualizar_status(
                "Sem snapshot disponível para esse tick."
            )
            return
        self._atualizar_paineis()

    def _executar_tudo(self) -> None:
        if self._simulador is None:
            return
        self._simulador.executar_ate_terminar()
        self._registrar_no_log(self._simulador.eventos, completo=True)
        self._atualizar_paineis()

    def _reiniciar(self) -> None:
        if self._simulador is None:
            return
        self._simulador.reiniciar()
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.configure(state="disabled")
        self._atualizar_paineis()

    def _exportar_svg(self) -> None:
        if self._simulador is None:
            messagebox.showinfo(
                "Sem simulação",
                "Carregue uma configuração e rode pelo menos um tick.",
                parent=self,
            )
            return
        caminho = filedialog.asksaveasfilename(
            title="Exportar Gantt para SVG",
            defaultextension=".svg",
            filetypes=[("SVG", "*.svg")],
        )
        if not caminho:
            return
        exp = ExportadorSVG(
            self._simulador.tarefas,
            self._simulador.processadores,
            self._simulador.eventos,
            self._simulador.tick_atual(),
        )
        try:
            exp.salvar(caminho)
        except OSError as e:
            messagebox.showerror("Erro ao salvar", str(e), parent=self)
            return
        self._painel_controle.atualizar_status(f"SVG salvo em {caminho}")

    def _editar_tarefa(self, tarefa_id: int) -> None:
        if self._simulador is None:
            return
        alvo = next(
            (t for t in self._simulador.tarefas if t.id == tarefa_id), None
        )
        if alvo is None:
            return
        dlg = DialogoEdicao(self, alvo)
        self.wait_window(dlg)
        if dlg.resultado is None:
            return
        try:
            self._simulador.aplicar_edicao_tcb(
                tarefa_id,
                novo_estado=dlg.resultado["estado"],
                nova_prioridade_estatica=dlg.resultado["prioridade"],
                novo_tempo_restante=dlg.resultado["tempo_restante"],
            )
        except ValueError as e:
            messagebox.showerror("Edição inválida", str(e), parent=self)
            return
        self._painel_controle.atualizar_status(
            f"Tarefa t{tarefa_id} editada; snapshots futuros descartados."
        )
        self._atualizar_paineis()

    def _mostrar_sobre(self) -> None:
        messagebox.showinfo(
            "Sobre",
            "Simulador de SO Multitarefa Preemptivo — Projeto A.\n\n"
            "Baseado em Carlos A. Maziero, "
            "'Sistemas Operacionais: Conceitos e Mecanismos' (2019), "
            "capítulos 4 a 6.\n\n"
            "Apenas Python stdlib + Tkinter.",
            parent=self,
        )

    # ------------------------------------------------------------------
    # Atualização
    # ------------------------------------------------------------------
    def _atualizar_paineis(self) -> None:
        if self._simulador is None:
            return
        sim = self._simulador
        self._painel_gantt.atualizar(
            sim.tarefas, sim.processadores, sim.eventos, sim.tick_atual()
        )
        self._painel_tarefas.atualizar(sim.tarefas)
        self._painel_controle.atualizar_tick(sim.tick_atual())

    def _registrar_no_log(
        self, eventos: list[Evento], completo: bool = False
    ) -> None:
        if not eventos:
            return
        self._log_text.configure(state="normal")
        if completo:
            self._log_text.delete("1.0", "end")
        for e in eventos:
            self._log_text.insert("end", str(e) + "\n")
        self._log_text.see("end")
        self._log_text.configure(state="disabled")
