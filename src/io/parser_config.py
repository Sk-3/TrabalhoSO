"""
Módulo ``parser_config``: leitor do arquivo de configuração.

Atende ao requisito 3.3 do Projeto A. Formato:

    algoritmo;quantum;qtde_cpus
    id;cor;ingresso;duracao;prioridade;lista_eventos
    id;cor;ingresso;duracao;prioridade;lista_eventos
    ...

- Comparações de string são **case-insensitive** (req. 3.3.2).
- Campos vazios usam **defaults** documentados (req. 3.2).
- Erros devem citar o número da linha em português claro (req. 13).

A classe ``ParserConfiguracao`` usa POO porque permite estender o
formato (ex.: comentários começando com ``#``, novos tipos de evento)
sem partir um deserializador procedural em pedaços.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from ..modelo.acao import AcaoTarefa, parsear_acao
from ..modelo.estado_tarefa import EstadoTarefa
from ..modelo.tcb import TCB
from ..utils.cores import normalizar_cor_hex
from ..escalonadores.registro import listar_escalonadores

# ----------------------------------------------------------------------
# Defaults (requisito 3.2; alpha: Projeto B, req. B-1.1)
# ----------------------------------------------------------------------
QUANTUM_PADRAO = 1
QTDE_CPUS_PADRAO = 1
ALPHA_PADRAO = 1
COR_PADRAO = "888888"
INGRESSO_PADRAO = 0
DURACAO_PADRAO = 1
PRIORIDADE_PADRAO = 1
EVENTOS_PADRAO: list[str] = []

logger = logging.getLogger(__name__)


class ErroConfiguracao(ValueError):
    """
    Erro de configuração com referência à linha do arquivo.

    Subclassifica ``ValueError`` para que tratamento genérico (na
    GUI ou em testes) ainda funcione, mas carrega ``linha`` para
    relatos amigáveis.
    """

    def __init__(self, mensagem: str, linha: Optional[int] = None) -> None:
        """Prefixa a mensagem com ``[linha N]`` quando a linha é conhecida."""
        prefixo = f"[linha {linha}] " if linha is not None else ""
        super().__init__(prefixo + mensagem)
        self.linha = linha
        self.mensagem_pura = mensagem


@dataclass
class ConfiguracaoSimulacao:
    """
    Resultado do parsing.

    Atributos:
        algoritmo: Nome canônico (uppercase) do escalonador.
        quantum: Tamanho do quantum em ticks. Para SRTF/PRIOp é
            apenas um limite superior (preempção é por evento); o
            PRIOPEnv (Projeto B) usa o quantum como gatilho de
            reavaliação do escalonador.
        qtde_cpus: Número de processadores.
        alpha: Fator de envelhecimento do PRIOPEnv (4º campo do
            cabeçalho — req. B-1.1). Ignorado pelos demais algoritmos.
        tarefas: Lista ordenada de TCBs já no estado NOVA.
    """

    algoritmo: str
    quantum: int
    qtde_cpus: int
    alpha: int = ALPHA_PADRAO
    tarefas: list[TCB] = field(default_factory=list)

    def __str__(self) -> str:
        return (
            f"ConfiguracaoSimulacao(algoritmo={self.algoritmo}, "
            f"quantum={self.quantum}, cpus={self.qtde_cpus}, "
            f"alpha={self.alpha}, tarefas={len(self.tarefas)})"
        )


class ParserConfiguracao:
    """
    Lê o arquivo no formato especificado e produz uma
    ``ConfiguracaoSimulacao``.

    Uso:
        >>> p = ParserConfiguracao()
        >>> cfg = p.carregar_arquivo("exemplos/exemplo_maziero_tab61.txt")

    O parser **não** instancia o escalonador — apenas valida que o
    nome existe no registry. A instanciação fica a cargo do
    ``Simulador``, que escolhe o momento adequado.
    """

    SEPARADOR = ";"

    def carregar_arquivo(self, caminho: str) -> ConfiguracaoSimulacao:
        """Carrega e parseia o arquivo do disco."""
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                conteudo = f.read()
        except OSError as exc:
            raise ErroConfiguracao(
                f"Não consegui abrir {caminho!r}: {exc}", linha=None
            ) from exc
        return self.carregar_texto(conteudo)

    def carregar_texto(self, texto: str) -> ConfiguracaoSimulacao:
        """
        Variante que recebe o conteúdo já como string (útil em testes).

        Linhas em branco e linhas começando com ``#`` são ignoradas
        (comentários informais).
        """
        linhas_brutas = texto.splitlines()

        # Lista de tuplas (numero_linha_arquivo, conteudo) já filtrada.
        linhas: list[tuple[int, str]] = []
        for n, linha in enumerate(linhas_brutas, start=1):
            limpa = linha.strip()
            if not limpa or limpa.startswith("#"):
                continue
            linhas.append((n, limpa))

        if not linhas:
            raise ErroConfiguracao("Arquivo de configuração vazio.")

        # Primeira linha útil = parâmetros gerais.
        n_cabecalho, cabecalho = linhas[0]
        algoritmo, quantum, qtde_cpus, alpha = self._parse_cabecalho(
            cabecalho, n_cabecalho
        )

        # Restantes = tarefas.
        tarefas: list[TCB] = []
        ids_vistos: set[int] = set()
        for n, linha in linhas[1:]:
            tcb = self._parse_linha_tarefa(linha, n)
            if tcb.id in ids_vistos:
                raise ErroConfiguracao(
                    f"Id de tarefa duplicado: {tcb.id}.", linha=n
                )
            ids_vistos.add(tcb.id)
            tarefas.append(tcb)

        if not tarefas:
            raise ErroConfiguracao(
                "Nenhuma tarefa definida — o arquivo precisa de pelo menos uma linha de tarefa."
            )

        # Ordena por id para padronizar — afeta apenas a ordem de
        # listagem (o escalonador não depende da ordem da lista de prontas).
        tarefas.sort(key=lambda t: t.id)

        return ConfiguracaoSimulacao(
            algoritmo=algoritmo,
            quantum=quantum,
            qtde_cpus=qtde_cpus,
            alpha=alpha,
            tarefas=tarefas,
        )

    # ------------------------------------------------------------------
    # Helpers de parsing
    # ------------------------------------------------------------------
    def _parse_cabecalho(self, linha: str, n: int) -> tuple[str, int, int, int]:
        """
        Extrai algoritmo / quantum / qtde_cpus [/ alpha].

        O 4º campo (alpha) é o fator de envelhecimento do PRIOPEnv
        (req. B-1.1: ``PRIOPEnv;5;2;1``). É opcional — configurações
        do Projeto A continuam válidas — e usa ``ALPHA_PADRAO`` quando
        ausente ou vazio.
        """
        partes = [p.strip() for p in linha.split(self.SEPARADOR)]
        if len(partes) < 3:
            raise ErroConfiguracao(
                "Cabeçalho precisa de 3 campos: algoritmo;quantum;qtde_cpus"
                "[;alpha].",
                linha=n,
            )

        algoritmo_bruto, quantum_bruto, cpus_bruto = partes[0], partes[1], partes[2]
        alpha_bruto = partes[3] if len(partes) >= 4 else ""

        if not algoritmo_bruto:
            raise ErroConfiguracao("Algoritmo de escalonamento ausente.", linha=n)

        algoritmo = algoritmo_bruto.upper()
        registrados = listar_escalonadores()
        if algoritmo not in registrados:
            raise ErroConfiguracao(
                f"Algoritmo {algoritmo_bruto!r} não suportado. "
                f"Disponíveis (case-insensitive): {', '.join(registrados) or '—'}.",
                linha=n,
            )

        quantum = self._parse_int_com_default(
            quantum_bruto, QUANTUM_PADRAO, "quantum", n, minimo=1
        )
        qtde_cpus = self._parse_int_com_default(
            cpus_bruto, QTDE_CPUS_PADRAO, "qtde_cpus", n, minimo=1
        )
        alpha = self._parse_int_com_default(
            alpha_bruto, ALPHA_PADRAO, "alpha", n, minimo=0
        )

        return algoritmo, quantum, qtde_cpus, alpha

    def _parse_linha_tarefa(self, linha: str, n: int) -> TCB:
        """Extrai um TCB de uma linha do arquivo."""
        partes = [p.strip() for p in linha.split(self.SEPARADOR)]
        # Aceitamos 5 campos (sem lista_eventos) ou 6+ (com eventos).
        if len(partes) < 5:
            raise ErroConfiguracao(
                "Linha de tarefa precisa de pelo menos 5 campos: "
                "id;cor;ingresso;duracao;prioridade[;lista_eventos].",
                linha=n,
            )

        id_bruto = partes[0]
        cor_bruto = partes[1]
        ingresso_bruto = partes[2]
        duracao_bruto = partes[3]
        prioridade_bruto = partes[4]
        eventos_bruto = partes[5:] if len(partes) >= 6 else []

        if not id_bruto:
            raise ErroConfiguracao("Campo 'id' não pode ser vazio.", linha=n)
        try:
            id_tarefa = int(id_bruto)
        except ValueError as e:
            raise ErroConfiguracao(
                f"Id da tarefa inválido: {id_bruto!r} (esperado inteiro).",
                linha=n,
            ) from e
        if id_tarefa <= 0:
            raise ErroConfiguracao(
                f"Id da tarefa deve ser positivo (recebi {id_tarefa}).",
                linha=n,
            )

        try:
            cor = normalizar_cor_hex(cor_bruto) if cor_bruto else COR_PADRAO
        except ValueError as e:
            raise ErroConfiguracao(str(e), linha=n) from e

        ingresso = self._parse_int_com_default(
            ingresso_bruto, INGRESSO_PADRAO, "ingresso", n, minimo=0
        )
        duracao = self._parse_int_com_default(
            duracao_bruto, DURACAO_PADRAO, "duracao", n, minimo=1
        )
        prioridade = self._parse_int_com_default(
            prioridade_bruto, PRIORIDADE_PADRAO, "prioridade", n
        )

        # Eventos brutos: o que vier depois do 5º campo. A string
        # original é preservada para logs; a interpretação (Projeto B)
        # produz a lista de ``AcaoTarefa``. Filtramos vazios.
        eventos = [e for e in eventos_bruto if e]
        acoes: list[AcaoTarefa] = []
        for ordem, token in enumerate(eventos):
            try:
                acoes.append(parsear_acao(token, ordem))
            except ValueError as e:
                raise ErroConfiguracao(str(e), linha=n) from e
        # Ações no mesmo instante mantêm a ordem do arquivo (B-2.5 e
        # B-3.5); instantes diferentes são processados em ordem
        # crescente — o sort estável garante os dois ao mesmo tempo.
        acoes.sort(key=lambda a: a.instante)

        return TCB(
            id=id_tarefa,
            cor=cor,
            instante_ingresso=ingresso,
            duracao_total=duracao,
            tempo_restante=duracao,
            prioridade_estatica=prioridade,
            prioridade_dinamica=prioridade,
            estado=EstadoTarefa.NOVA,
            lista_eventos_brutos=eventos,
            acoes=acoes,
        )

    @staticmethod
    def _parse_int_com_default(
        valor_bruto: str,
        padrao: int,
        nome_campo: str,
        n_linha: int,
        minimo: Optional[int] = None,
    ) -> int:
        """
        Converte ``valor_bruto`` para inteiro, usando ``padrao`` se
        vier vazio. Aplica ``minimo`` quando especificado (validação
        do parser).
        """
        if not valor_bruto:
            logger.debug(
                "Campo %s vazio na linha %d, usando padrão %d",
                nome_campo,
                n_linha,
                padrao,
            )
            valor = padrao
        else:
            try:
                valor = int(valor_bruto)
            except ValueError as e:
                raise ErroConfiguracao(
                    f"Campo {nome_campo!r} inválido: {valor_bruto!r} "
                    f"(esperado inteiro).",
                    linha=n_linha,
                ) from e
        if minimo is not None and valor < minimo:
            raise ErroConfiguracao(
                f"Campo {nome_campo!r} deve ser >= {minimo} (recebi {valor}).",
                linha=n_linha,
            )
        return valor
