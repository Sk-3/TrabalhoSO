"""
Módulo ``gerador_uml``: geração automática de diagramas UML em PlantUML.

Uso:
    $ python -m src.utils.gerador_uml

Lê as classes dos pacotes ``modelo``, ``escalonadores`` e ``nucleo``
via ``inspect`` (stdlib), monta um arquivo ``docs/uml_classes.puml`` e
um arquivo de diagrama de estados ``docs/uml_estados.puml`` (este
último escrito à mão, modelando a Figura 4.7 do Maziero).

Não usa nenhuma biblioteca externa (req. 9.1 do prompt). A renderização
em SVG depende de PlantUML (online ou extensão IDE), conforme orientação
do README.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil
import sys
import typing
from pathlib import Path
from types import ModuleType


logger = logging.getLogger(__name__)

# Pacotes a serem percorridos.
PACOTES_ALVO = ["src.modelo", "src.escalonadores", "src.nucleo"]


def _formatar_anotacao(anotacao: object) -> str:
    """
    Converte uma anotação de tipo (do ``__annotations__``) em string
    legível para PlantUML.
    """
    if anotacao is inspect.Parameter.empty:
        return "Any"
    if isinstance(anotacao, str):
        return anotacao
    try:
        return typing.get_type_hints  # noqa: F841 (apenas para sondar)
    except Exception:
        pass
    return getattr(anotacao, "__name__", str(anotacao)).replace(
        "typing.", ""
    )


def _coletar_classes(modulo: ModuleType) -> list[type]:
    """
    Retorna as classes definidas dentro de ``modulo`` (ignora
    importadas de outros módulos).
    """
    classes: list[type] = []
    for nome, obj in vars(modulo).items():
        if not inspect.isclass(obj):
            continue
        if obj.__module__ != modulo.__name__:
            continue
        if nome.startswith("_"):
            continue
        classes.append(obj)
    return classes


def _walk_modulos(pacote_nome: str) -> list[ModuleType]:
    """
    Importa o pacote e retorna todos os módulos filhos (não recursivo
    — os pacotes alvo são planos).
    """
    pacote = importlib.import_module(pacote_nome)
    modulos: list[ModuleType] = []
    if hasattr(pacote, "__path__"):
        for info in pkgutil.iter_modules(pacote.__path__):
            full = f"{pacote_nome}.{info.name}"
            try:
                m = importlib.import_module(full)
                modulos.append(m)
            except Exception as e:  # pragma: no cover
                logger.warning("Falha ao importar %s: %s", full, e)
    else:
        modulos.append(pacote)
    return modulos


def _formatar_atributos(cls: type) -> list[str]:
    """Lista atributos com type hints, ignorando dunders/privados."""
    hints: dict[str, object] = {}
    try:
        hints = typing.get_type_hints(cls)
    except Exception:
        # Em classes com forward references não resolvidas, caímos
        # para __annotations__ raw.
        hints = getattr(cls, "__annotations__", {}) or {}

    saida: list[str] = []
    for nome, anot in hints.items():
        if nome.startswith("_"):
            continue
        tipo_str = _tipo_para_str(anot)
        saida.append(f"+ {nome}: {tipo_str}")
    return saida


def _tipo_para_str(anot: object) -> str:
    """Converte anotação em string compacta."""
    if anot is None or anot is type(None):
        return "None"
    if isinstance(anot, str):
        return anot
    nome = getattr(anot, "__name__", None)
    if nome:
        return nome
    s = str(anot)
    return s.replace("typing.", "")


def _formatar_metodos(cls: type) -> list[str]:
    """Métodos públicos com assinatura compacta."""
    saida: list[str] = []
    for nome, membro in inspect.getmembers(cls):
        if nome.startswith("_"):
            continue
        if not (inspect.isfunction(membro) or inspect.ismethod(membro)):
            continue
        # Só métodos definidos nesta classe (não herdados).
        if membro.__qualname__.split(".")[0] != cls.__name__:
            continue
        try:
            sig = inspect.signature(membro)
        except (TypeError, ValueError):
            continue
        params = []
        for p in sig.parameters.values():
            if p.name == "self":
                continue
            t = _tipo_para_str(p.annotation) if p.annotation is not inspect.Parameter.empty else ""
            if t:
                params.append(f"{p.name}: {t}")
            else:
                params.append(p.name)
        retorno = (
            _tipo_para_str(sig.return_annotation)
            if sig.return_annotation is not inspect.Signature.empty
            else "void"
        )
        saida.append(f"+ {nome}({', '.join(params)}): {retorno}")
    return saida


def _formatar_classe(cls: type) -> str:
    """Bloco PlantUML para uma classe."""
    nome = cls.__name__
    bases = [
        b.__name__
        for b in cls.__bases__
        if b is not object and b.__module__ != "builtins"
    ]

    # Enums recebem estereótipo <<enumeration>>.
    eh_enum = (
        "Enum" in [b.__name__ for b in cls.__mro__]
        and cls.__name__ != "Enum"
    )

    lines: list[str] = []
    cabecalho = f"class {nome}"
    if eh_enum:
        cabecalho += " <<enumeration>>"
    lines.append(f"{cabecalho} {{")

    if eh_enum:
        for membro in cls:  # type: ignore[attr-defined]
            lines.append(f"  {membro.name}")
    else:
        for atr in _formatar_atributos(cls):
            lines.append(f"  {atr}")
        metodos = _formatar_metodos(cls)
        if metodos:
            lines.append("  --")
            for m in metodos:
                lines.append(f"  {m}")
    lines.append("}")
    relacoes: list[str] = []
    for base_nome in bases:
        relacoes.append(f"{base_nome} <|-- {nome}")
    return "\n".join(lines) + "\n" + ("\n".join(relacoes) + "\n" if relacoes else "")


def gerar_uml_classes() -> str:
    """Gera o conteúdo PlantUML do diagrama de classes."""
    blocos: list[str] = []
    blocos.append("@startuml uml_classes")
    blocos.append("title Simulador SO — Diagrama de classes (Projeto A)")
    blocos.append("skinparam classAttributeIconSize 0")
    blocos.append("skinparam shadowing false")
    blocos.append("skinparam classBackgroundColor #FAFAFA")
    blocos.append("")

    classes_vistas: set[str] = set()
    for pacote in PACOTES_ALVO:
        try:
            modulos = _walk_modulos(pacote)
        except ImportError as e:
            logger.warning("Não consegui importar %s: %s", pacote, e)
            continue
        blocos.append(f"package {pacote.split('.')[-1]} {{")
        for m in modulos:
            for cls in _coletar_classes(m):
                if cls.__name__ in classes_vistas:
                    continue
                classes_vistas.add(cls.__name__)
                blocos.append(_formatar_classe(cls))
        blocos.append("}")
        blocos.append("")

    # Dependências semânticas marcadas manualmente.
    blocos.append("' Dependências semânticas")
    blocos.append("Simulador --> Despachante")
    blocos.append("Simulador --> Historico")
    blocos.append("Simulador --> RelogioGlobal")
    blocos.append("Simulador --> TCB")
    blocos.append("Simulador --> Processador")
    blocos.append("Despachante --> Escalonador")
    blocos.append("Snapshot --> TCB")
    blocos.append("Snapshot --> Processador")
    blocos.append("TCB --> EstadoTarefa")
    blocos.append("Processador --> TCB")
    blocos.append("@enduml")
    return "\n".join(blocos) + "\n"


def gerar_uml_estados() -> str:
    """
    Diagrama de estados de uma tarefa.

    Modelagem da Figura 4.7 do Maziero (escrita à mão para destacar
    semântica que ``inspect`` não capta).
    """
    return (
        "@startuml uml_estados\n"
        "title Estados de uma tarefa (Projeto A — base para Projeto B)\n"
        "[*] --> NOVA\n"
        "NOVA --> PRONTA : admissão (instante_ingresso)\n"
        "PRONTA --> EXECUTANDO : despachada\n"
        "EXECUTANDO --> PRONTA : preempção (SRTF / PRIOp / fim de quantum)\n"
        "EXECUTANDO --> SUSPENSA : E/S ou mutex (Projeto B)\n"
        "SUSPENSA --> PRONTA : recurso liberado (Projeto B)\n"
        "EXECUTANDO --> TERMINADA : tempo_restante == 0\n"
        "TERMINADA --> [*]\n"
        "@enduml\n"
    )


def main() -> int:
    """CLI: regenera os arquivos PlantUML."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raiz = Path(__file__).resolve().parents[2]  # .../simulador_so/
    docs = raiz / "docs"
    docs.mkdir(parents=True, exist_ok=True)

    # Garante que `src` é importável a partir da raiz do projeto.
    sys.path.insert(0, str(raiz))

    classes_path = docs / "uml_classes.puml"
    estados_path = docs / "uml_estados.puml"

    classes_path.write_text(gerar_uml_classes(), encoding="utf-8")
    estados_path.write_text(gerar_uml_estados(), encoding="utf-8")

    logger.info("Gerado: %s", classes_path)
    logger.info("Gerado: %s", estados_path)
    logger.info(
        "Para visualizar, cole o conteúdo em http://www.plantuml.com/plantuml "
        "ou use a extensão PlantUML (VS Code / IntelliJ)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
