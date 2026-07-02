"""
Módulo ``dialogo_edicao``: janela modal para editar um TCB.

Atende ao requisito 3.4: o usuário pode alterar estado, prioridade e
tempo restante em qualquer ponto da execução. Após confirmar, o
``Simulador`` invalida snapshots futuros.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional

from ..modelo.estado_tarefa import EstadoTarefa
from ..modelo.tcb import TCB


class DialogoEdicao(tk.Toplevel):
    """
    Janela modal para editar um TCB.

    Resultado em ``self.resultado``: ``None`` se cancelado, ou um dict
    com as chaves ``estado``, ``prioridade``, ``tempo_restante``.
    """

    def __init__(self, pai: tk.Misc, tarefa: TCB) -> None:
        """Abre o modal pré-preenchido com os valores atuais de ``tarefa``."""
        super().__init__(pai)
        self.title(f"Editar tarefa t{tarefa.id}")
        self.transient(pai)
        self.grab_set()
        self.resizable(False, False)

        self._tarefa = tarefa
        self.resultado: Optional[dict] = None

        self._var_estado = tk.StringVar(value=tarefa.estado.value)
        self._var_prio = tk.StringVar(value=str(tarefa.prioridade_estatica))
        self._var_rest = tk.StringVar(value=str(tarefa.tempo_restante))

        self._construir()
        self._centralizar(pai)
        self.wait_visibility()
        self.focus_force()

    def _construir(self) -> None:
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)

        # Identificação (read-only).
        ttk.Label(frm, text=f"Tarefa: t{self._tarefa.id}",
                  font=("Arial", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        ttk.Label(frm, text=f"Cor: #{self._tarefa.cor}").grid(
            row=1, column=0, sticky="w"
        )
        ttk.Label(frm, text=f"Duração total: {self._tarefa.duracao_total}").grid(
            row=1, column=1, sticky="e"
        )
        ttk.Separator(frm, orient="horizontal").grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=6
        )

        # Estado (combobox).
        ttk.Label(frm, text="Estado:").grid(row=3, column=0, sticky="w")
        cb = ttk.Combobox(
            frm, textvariable=self._var_estado,
            values=[e.value for e in EstadoTarefa],
            state="readonly", width=12,
        )
        cb.grid(row=3, column=1, sticky="ew", padx=4, pady=2)

        # Prioridade.
        ttk.Label(frm, text="Prioridade estática:").grid(
            row=4, column=0, sticky="w"
        )
        ttk.Entry(frm, textvariable=self._var_prio, width=14).grid(
            row=4, column=1, sticky="ew", padx=4, pady=2
        )

        # Tempo restante.
        ttk.Label(frm, text="Tempo restante:").grid(
            row=5, column=0, sticky="w"
        )
        ttk.Entry(frm, textvariable=self._var_rest, width=14).grid(
            row=5, column=1, sticky="ew", padx=4, pady=2
        )

        ttk.Label(
            frm, text="Confirmar invalida snapshots futuros (Req. 3.4).",
            foreground="#666", font=("Arial", 9, "italic"),
        ).grid(row=6, column=0, columnspan=2, pady=(8, 4))

        botoes = ttk.Frame(frm)
        botoes.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(botoes, text="Cancelar", command=self._cancelar).pack(
            side="right", padx=4
        )
        ttk.Button(botoes, text="OK", command=self._confirmar).pack(
            side="right", padx=4
        )

        frm.columnconfigure(1, weight=1)

        self.bind("<Escape>", lambda _e: self._cancelar())
        self.bind("<Return>", lambda _e: self._confirmar())

    def _centralizar(self, pai: tk.Misc) -> None:
        self.update_idletasks()
        x = pai.winfo_rootx() + pai.winfo_width() // 2 - self.winfo_width() // 2
        y = pai.winfo_rooty() + pai.winfo_height() // 2 - self.winfo_height() // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    # ------------------------------------------------------------------
    def _confirmar(self) -> None:
        try:
            prio = int(self._var_prio.get())
            rest = int(self._var_rest.get())
        except ValueError:
            messagebox.showerror(
                "Valor inválido",
                "Prioridade e tempo restante precisam ser inteiros.",
                parent=self,
            )
            return
        if rest < 0:
            messagebox.showerror(
                "Valor inválido", "Tempo restante não pode ser negativo.", parent=self
            )
            return
        try:
            estado = EstadoTarefa(self._var_estado.get())
        except ValueError:
            messagebox.showerror(
                "Estado inválido", "Selecione um estado válido.", parent=self
            )
            return

        self.resultado = {
            "estado": estado,
            "prioridade": prio,
            "tempo_restante": rest,
        }
        self.destroy()

    def _cancelar(self) -> None:
        self.resultado = None
        self.destroy()
