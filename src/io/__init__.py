"""
Subpacote ``io``: leitura/escrita de arquivos do simulador.

Hoje contém apenas o parser do arquivo de configuração; futuramente
poderá conter exportadores adicionais.
"""

from .parser_config import (
    ConfiguracaoSimulacao,
    ParserConfiguracao,
    ErroConfiguracao,
)

__all__ = [
    "ConfiguracaoSimulacao",
    "ParserConfiguracao",
    "ErroConfiguracao",
]
