"""
Subpacote ``utils``: utilidades transversais.

Inclui manipulação de cores e o gerador de UML por introspecção.
"""

from .cores import normalizar_cor_hex, escurecer_hex, contraste_texto

__all__ = ["normalizar_cor_hex", "escurecer_hex", "contraste_texto"]
