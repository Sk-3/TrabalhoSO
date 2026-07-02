"""
Módulo ``registro``: registry de escalonadores baseado em decorator.

Atende ao requisito 4.2 do Projeto A: "deve ser possível plugar um novo
algoritmo de escalonamento sem alterar o código do simulador". Aqui
implementamos isso com um dicionário interno e um decorator.

Por que um dict simples e não um plugin loader? Para o porte deste
projeto (poucos algoritmos), a complexidade de varrer diretórios é
desnecessária. Basta importar o módulo do escalonador e o decorator
faz o registro.
"""

from __future__ import annotations

from typing import Callable, Type

from .base import Escalonador

# Mapa nome-em-uppercase -> classe Escalonador.
# Usar uppercase elimina ambiguidade na busca case-insensitive
# (requisito 3.3.2).
_REGISTRO: dict[str, Type[Escalonador]] = {}


def registrar_escalonador(nome: str) -> Callable[[Type[Escalonador]], Type[Escalonador]]:
    """
    Decorator que adiciona uma classe ao registro.

    Uso:
        >>> @registrar_escalonador("SRTF")
        ... class EscalonadorSRTF(Escalonador):
        ...     ...

    A comparação posterior (no parser) é case-insensitive: ``"srtf"``,
    ``"SRTF"``, ``"SrTf"`` resolvem para a mesma classe.
    """
    nome_normalizado = nome.strip().upper()
    if not nome_normalizado:
        raise ValueError("Nome do escalonador não pode ser vazio.")

    def _decorator(cls: Type[Escalonador]) -> Type[Escalonador]:
        if not issubclass(cls, Escalonador):
            raise TypeError(
                f"{cls.__name__} precisa herdar de Escalonador para ser registrado."
            )
        if nome_normalizado in _REGISTRO:
            # Permitimos sobrescrever em re-imports (útil em testes/REPL),
            # mas alertamos para não mascarar bugs.
            import logging

            logging.getLogger(__name__).warning(
                "Sobrescrevendo escalonador %r (era %s, agora %s)",
                nome_normalizado,
                _REGISTRO[nome_normalizado].__name__,
                cls.__name__,
            )
        cls.nome = nome_normalizado
        _REGISTRO[nome_normalizado] = cls
        return cls

    return _decorator


def obter_escalonador(nome: str) -> Escalonador:
    """
    Instancia o escalonador correspondente a ``nome`` (case-insensitive).

    Levanta ``KeyError`` com mensagem útil se o nome não estiver
    registrado — o parser de configuração propaga essa exceção como
    erro de validação para o usuário.
    """
    chave = nome.strip().upper()
    if chave not in _REGISTRO:
        disponiveis = ", ".join(sorted(_REGISTRO)) or "(nenhum)"
        raise KeyError(
            f"Escalonador {nome!r} não registrado. "
            f"Disponíveis: {disponiveis}."
        )
    return _REGISTRO[chave]()


def listar_escalonadores() -> list[str]:
    """Retorna os nomes registrados (em uppercase) ordenados."""
    return sorted(_REGISTRO)
