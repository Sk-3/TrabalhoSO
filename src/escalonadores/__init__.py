"""
Subpacote ``escalonadores``: implementações dos algoritmos de escalonamento.

Adicionar um novo escalonador consiste em:
1. Criar uma classe que herda de ``Escalonador``.
2. Decorá-la com ``@registrar_escalonador("NOME")``.
3. Importar o módulo (este ``__init__`` faz isso por você).

Nenhuma alteração no núcleo do simulador é necessária — requisito 4.2.
"""

from .base import Escalonador
from .registro import registrar_escalonador, obter_escalonador, listar_escalonadores

# Importações com efeito colateral: cada módulo registra a si mesmo via
# decorator no momento do import. Mantemos a lista explícita para não
# depender de varredura de diretório (mais seguro e previsível).
from . import srtf  # noqa: F401  -- registra SRTF
from . import priop  # noqa: F401  -- registra PRIOp
from . import priopenv  # noqa: F401  -- registra PRIOPEnv (Projeto B)

__all__ = [
    "Escalonador",
    "registrar_escalonador",
    "obter_escalonador",
    "listar_escalonadores",
]
