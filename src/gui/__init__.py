"""
Subpacote ``gui``: interface gráfica em Tkinter.

Componentes (cada um em seu módulo):
- ``JanelaPrincipal``: root + layout geral.
- ``PainelGantt``: Canvas com o gráfico.
- ``PainelControle``: botões e atalhos.
- ``PainelTarefas``: tabela com os TCBs.
- ``DialogoEdicao``: edição de um TCB selecionado.
- ``ExportadorSVG``: serialização do Gantt para arquivo .svg.
"""

from .exportador_imagem import ExportadorSVG

# JanelaPrincipal é importada por ``main.py`` diretamente para evitar
# que ``import src.gui`` puxe o Tk em ambientes sem display (testes).
__all__ = ["ExportadorSVG"]
