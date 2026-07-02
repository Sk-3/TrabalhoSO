"""
Módulo ``painel_tarefas``: tabela com os TCBs (Treeview).

Mostra cada tarefa em uma linha, com colunas relevantes para o
Projeto A. Duplo clique abre o ``DialogoEdicao`` (req. 3.4 — edição
em qualquer ponto).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Iterable, Optional

from ..modelo.tcb import TCB


class PainelTarefas(ttk.LabelFrame):
    """
    Painel com tabela das tarefas.

    Atualizado a cada tick; mantém seleção entre redesenhos quando
    possível.
    """

    COLUNAS = (
        ("id", "ID", 36),
        ("estado", "Estado", 90),
        ("ingresso", "Ingresso", 70),
        ("duracao", "Dur.", 50),
        ("restante", "Rest.", 50),
        ("prio", "Prio", 46),
        ("priod", "PrioD", 50),
        ("cpu", "CPU", 46),
        ("mutex", "Mutex", 64),
        ("termino", "Term.", 56),
    )

    def __init__(
        self,
        pai: tk.Misc,
        ao_editar: Callable[[int], None],
    ) -> None:
        """Cria a Treeview de TCBs; ``ao_editar`` recebe o id no duplo clique."""
        super().__init__(pai, text="Tarefas (TCBs)", padding=4)
        self._ao_editar = ao_editar

        cols = [c[0] for c in self.COLUNAS]
        self._tree = ttk.Treeview(
            self, columns=cols, show="headings", height=8,
        )
        for chave, titulo, largura in self.COLUNAS:
            self._tree.heading(chave, text=titulo)
            self._tree.column(chave, width=largura, anchor="center")

        scroll = ttk.Scrollbar(self, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self._tree.bind("<Double-1>", self._ao_duplo_clique)

    def atualizar(self, tarefas: Iterable[TCB]) -> None:
        """Repopula a tabela mantendo a seleção, se possível."""
        sel_ids = self._tree.selection()
        sel_ids_str = list(sel_ids)
        self._tree.delete(*self._tree.get_children())
        for t in sorted(tarefas, key=lambda t: t.id):
            # Coluna "Mutex": mutexes possuídos, e "?N" quando está
            # bloqueada esperando o mutex N (Projeto B).
            info_mutex = ",".join(str(m) for m in t.mutexes_possuidos) or "—"
            if t.mutex_esperando is not None:
                info_mutex += f" ?{t.mutex_esperando}"
            self._tree.insert(
                "", "end", iid=str(t.id),
                values=(
                    t.id,
                    str(t.estado),
                    t.instante_ingresso,
                    t.duracao_total,
                    t.tempo_restante,
                    t.prioridade_estatica,
                    t.prioridade_dinamica,
                    t.processador_atual if t.processador_atual is not None else "—",
                    info_mutex,
                    t.instante_termino if t.instante_termino is not None else "—",
                ),
                tags=(f"cor_{t.cor}",),
            )
            # Configura tag com a cor de fundo da linha (suave).
            try:
                self._tree.tag_configure(f"cor_{t.cor}", background=f"#{t.cor}33")
            except tk.TclError:
                # Algumas plataformas não suportam alpha em hex; ignora.
                pass
        # Restaura seleção se o id ainda existir.
        for sid in sel_ids_str:
            if self._tree.exists(sid):
                self._tree.selection_add(sid)

    def _ao_duplo_clique(self, _evento: tk.Event) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        try:
            id_tarefa = int(sel[0])
        except ValueError:
            return
        self._ao_editar(id_tarefa)

    def selecao_atual(self) -> Optional[int]:
        """Id da tarefa selecionada na tabela, ou ``None``."""
        sel = self._tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None
