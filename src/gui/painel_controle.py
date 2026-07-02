"""
Módulo ``painel_controle``: botões e atalhos de execução.

Atende aos requisitos 1.5.1 (passo-a-passo), 1.5.2 (avançar/retroceder),
1.5.3 (executar tudo) e 5 (interface intuitiva, atalhos).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional


class PainelControle(ttk.LabelFrame):
    """
    Painel com botões de execução e display do tick atual.

    Callbacks devem ser injetados pela ``JanelaPrincipal`` — o painel
    não conhece o ``Simulador`` diretamente, mantendo a separação MVC.
    """

    def __init__(
        self,
        pai: tk.Misc,
        ao_avancar: Callable[[], None],
        ao_retroceder: Callable[[], None],
        ao_executar_tudo: Callable[[], None],
        ao_reiniciar: Callable[[], None],
        ao_exportar: Callable[[], None],
        ao_abrir: Callable[[], None],
    ) -> None:
        """Guarda os callbacks injetados e constrói os botões."""
        super().__init__(pai, text="Controle", padding=8)
        self._ao_avancar = ao_avancar
        self._ao_retroceder = ao_retroceder
        self._ao_executar_tudo = ao_executar_tudo
        self._ao_reiniciar = ao_reiniciar
        self._ao_exportar = ao_exportar
        self._ao_abrir = ao_abrir

        self._var_tick = tk.StringVar(value="t = 0")
        self._var_status = tk.StringVar(value="aguardando carregar configuração")

        self._construir()

    def _construir(self) -> None:
        # Botões em duas linhas para caber em janelas estreitas.
        btn_abrir = ttk.Button(
            self, text="Abrir config", command=self._ao_abrir
        )
        btn_retroceder = ttk.Button(
            self, text="◀ Retroceder", command=self._ao_retroceder
        )
        btn_avancar = ttk.Button(
            self, text="▶ Avançar", command=self._ao_avancar
        )
        btn_tudo = ttk.Button(
            self, text="▶▶ Executar tudo", command=self._ao_executar_tudo
        )
        btn_reiniciar = ttk.Button(
            self, text="⟲ Reiniciar", command=self._ao_reiniciar
        )
        btn_exportar = ttk.Button(
            self, text="💾 Exportar SVG", command=self._ao_exportar
        )

        for i, b in enumerate(
            (btn_abrir, btn_retroceder, btn_avancar, btn_tudo, btn_reiniciar, btn_exportar)
        ):
            b.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
            self._tooltip(b, b.cget("text"))

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)

        # Display do tick atual.
        ttk.Separator(self, orient="horizontal").grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=6
        )
        ttk.Label(self, textvariable=self._var_tick,
                  font=("Arial", 14, "bold")).grid(
            row=4, column=0, columnspan=2, pady=2
        )
        ttk.Label(self, textvariable=self._var_status,
                  foreground="#555").grid(
            row=5, column=0, columnspan=2, sticky="ew"
        )

    def atualizar_tick(self, tick: int) -> None:
        """Atualiza o display 't = N' com o tick corrente."""
        self._var_tick.set(f"t = {tick}")

    def atualizar_status(self, mensagem: str) -> None:
        """Mostra ``mensagem`` na linha de status do painel."""
        self._var_status.set(mensagem)

    # ------------------------------------------------------------------
    # Tooltip simples (sem dependências)
    # ------------------------------------------------------------------
    @staticmethod
    def _tooltip(widget: tk.Widget, texto: str) -> None:
        """Pequeno tooltip ao passar o mouse."""
        # Implementação minimalista para evitar libs externas.
        tip: dict[str, Optional[tk.Toplevel]] = {"win": None}

        def mostrar(_e: tk.Event) -> None:
            if tip["win"] is not None:
                return
            x = widget.winfo_rootx() + 10
            y = widget.winfo_rooty() + widget.winfo_height() + 2
            t = tk.Toplevel(widget)
            t.wm_overrideredirect(True)
            t.wm_geometry(f"+{x}+{y}")
            ttk.Label(
                t, text=texto, background="#FFFFE0", relief="solid",
                borderwidth=1, padding=(4, 2),
            ).pack()
            tip["win"] = t

        def esconder(_e: tk.Event) -> None:
            t = tip["win"]
            if t is not None:
                t.destroy()
                tip["win"] = None

        widget.bind("<Enter>", mostrar)
        widget.bind("<Leave>", esconder)
