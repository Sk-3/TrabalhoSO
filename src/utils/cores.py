"""
Módulo ``cores``: utilidades para manipulação de cores RGB hexadecimais.

O simulador usa cores em formato hex sem ``#`` (ex.: ``"3366CC"``)
nos arquivos de configuração. O Tkinter aceita o mesmo padrão prefixado
por ``#``. Estas funções mediam essa conversão e produzem variantes
(versão mais escura para borda, cor de texto contrastante).

Sem dependências externas — apenas aritmética inteira.
"""

from __future__ import annotations


def normalizar_cor_hex(valor: str) -> str:
    """
    Converte ``"#RRGGBB"`` ou ``"RRGGBB"`` para o formato canônico
    ``"RRGGBB"`` em maiúsculas.

    Levanta ``ValueError`` se o formato for inválido — usado pelo
    parser de configuração para validar a coluna ``cor``.
    """
    if not isinstance(valor, str):
        raise ValueError(f"cor precisa ser string, recebi {type(valor).__name__}")
    v = valor.strip()
    if v.startswith("#"):
        v = v[1:]
    if len(v) != 6 or any(c not in "0123456789abcdefABCDEF" for c in v):
        raise ValueError(
            f"cor inválida: {valor!r}. Esperado 6 dígitos hexadecimais."
        )
    return v.upper()


def hex_para_rgb(hexstr: str) -> tuple[int, int, int]:
    """Converte ``"RRGGBB"`` em ``(r, g, b)`` 0..255."""
    h = normalizar_cor_hex(hexstr)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_para_hex(r: int, g: int, b: int) -> str:
    """Converte ``(r, g, b)`` 0..255 em ``"RRGGBB"``."""
    r2 = max(0, min(255, r))
    g2 = max(0, min(255, g))
    b2 = max(0, min(255, b))
    return f"{r2:02X}{g2:02X}{b2:02X}"


def escurecer_hex(hexstr: str, fator: float = 0.6) -> str:
    """
    Retorna uma versão mais escura da cor.

    Útil para desenhar a borda do retângulo de execução com cor
    derivada da tarefa, dando aparência polida sem precisar configurar
    duas cores na configuração.
    """
    r, g, b = hex_para_rgb(hexstr)
    return rgb_para_hex(int(r * fator), int(g * fator), int(b * fator))


def contraste_texto(hexstr: str) -> str:
    """
    Retorna ``"000000"`` ou ``"FFFFFF"`` conforme melhor contraste.

    Usa a fórmula de luminância relativa (aproximação clássica YIQ).
    Necessário para desenhar o rótulo ``CPU0`` legível dentro do
    retângulo da tarefa, independente da cor escolhida pelo usuário.
    """
    r, g, b = hex_para_rgb(hexstr)
    luminancia = (r * 299 + g * 587 + b * 114) / 1000
    return "000000" if luminancia > 128 else "FFFFFF"


def com_hash(hexstr: str) -> str:
    """Acrescenta ``#`` no início (formato esperado pelo Tkinter)."""
    return "#" + normalizar_cor_hex(hexstr)
