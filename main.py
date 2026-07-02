"""
Ponto de entrada do simulador.

Executa a janela Tkinter. Verifica a versão mínima do Python (3.10)
conforme requisito do prompt e configura logging básico — o código não
usa ``print`` para depuração (req. boas práticas).

Como rodar:
    $ python main.py

Sem nenhum ``pip install`` — só stdlib (req. 5).
"""

from __future__ import annotations

import logging
import sys


VERSAO_MINIMA = (3, 10)


def _checar_versao() -> None:
    """Aborta se Python < 3.10."""
    if sys.version_info < VERSAO_MINIMA:
        atual = ".".join(str(p) for p in sys.version_info[:3])
        minima = ".".join(str(p) for p in VERSAO_MINIMA)
        sys.stderr.write(
            f"Erro: este simulador exige Python >= {minima} "
            f"(detectado {atual}).\n"
        )
        sys.exit(1)


def main() -> None:
    """Inicia a aplicação."""
    _checar_versao()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # Import tardio para que erros de versão sejam relatados antes de
    # carregar Tk (que pode falhar com mensagem confusa em sistemas
    # sem display).
    from src.gui.janela_principal import JanelaPrincipal

    app = JanelaPrincipal()
    app.mainloop()


if __name__ == "__main__":
    main()
