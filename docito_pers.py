"""Precificação dos personalizados (Ninho Temático) — Fase 10.

Espelha web/src/lib/precos.ts e as funções do banco (private.docito_pers_*). A TABELA DE PERCENTUAIS NÃO É DEFINIDA AQUI:
a fonte única é a linha 'precificacao_pers' de public.docito_ajustes no banco oficial (editada no Docito Studio, só proprietárias).
O padrão abaixo só é usado quando o banco ainda não tem configuração (e é sempre aceito pelo banco).

T = P × M(Q)/100 para Q < 100 (M interpolado linearmente entre as âncoras, sobre o TOTAL), T = P × Q/100 para Q ≥ 100; Q = 0 → 0.
Q é a quantidade do GRUPO de produção (mesmo tema/projeto + mesmo preço-base). Sem tema informado a linha não agrupa.
"""
import math
import re

PRECO_MINIMO = 180.0
PRECO_MAXIMO = 99999.99
ANCORAS = (1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 99, 100)
TABELA_PADRAO = (24.76, 27.8, 31.6, 35.4, 39.2, 43.0, 46.8, 50.6, 54.4, 58.2, 62.0, 65.8, 69.6, 73.4, 77.2, 81.0, 84.8, 88.6, 92.4, 96.2, 99.24, 100.0)


def preco_valido(preco_cento):
    try:
        return math.isfinite(float(preco_cento)) and PRECO_MINIMO <= float(preco_cento) <= PRECO_MAXIMO
    except (TypeError, ValueError):
        return False


def validar_tabela(tabela):
    """Lista de erros (vazia = válida). Mesmas regras do Studio e do banco."""
    try:
        v = [float(x) for x in tabela]
    except (TypeError, ValueError):
        return ["Tabela com valores inválidos."]
    if len(v) != len(ANCORAS) or any(not math.isfinite(x) for x in v):
        return ["Tabela incompleta ou com valores inválidos."]
    erros = []
    if v[-1] != 100:
        erros.append("O percentual de 100 unidades deve ser 100%.")
    for k, q in enumerate(ANCORAS):
        if v[k] <= 0:
            erros.append("Há percentuais negativos ou zerados.")
        if q < 100 and v[k] > 100:
            erros.append(f"{q} unidades não podem custar mais que o cento.")
        if v[k] < q - 1e-9:
            erros.append(f"{q} unidades: percentual abaixo do proporcional simples.")
        if k and v[k] < v[k - 1] - 1e-9:
            erros.append(f"{q} unidades custam menos que {ANCORAS[k - 1]}.")
        if k and v[k] / q > v[k - 1] / ANCORAS[k - 1] + 1e-9:
            erros.append(f"O preço médio por doce aumenta de {ANCORAS[k - 1]} para {q} unidades.")
    return list(dict.fromkeys(erros))


def percentual_personalizado(qtd, tabela=None):
    t = tuple(tabela) if tabela and len(tabela) == len(ANCORAS) else TABELA_PADRAO
    if qtd >= 100:
        return float(qtd)
    if qtd <= 1:
        return float(t[0])
    for k in range(len(ANCORAS) - 1):
        qi, qf = ANCORAS[k], ANCORAS[k + 1]
        if qtd <= qf:
            return float(t[k]) + (float(t[k + 1]) - float(t[k])) * (qtd - qi) / (qf - qi)
    return 100.0


def total_personalizado(preco_cento, qtd, tabela=None):
    preco_cento = float(preco_cento)
    qtd = int(qtd)
    if not math.isfinite(preco_cento) or preco_cento <= 0 or qtd <= 0:
        return 0.0
    if qtd >= 100:
        return (preco_cento * qtd) / 100
    return (preco_cento * percentual_personalizado(qtd, tabela)) / 100


def total_docito(preco_cento, qtd, percentual=None):
    """Fórmula Docito anterior (itens já gravados com preco_modo 'docito'): preservada para NÃO divergir do Studio/banco ao editar."""
    preco_cento = float(preco_cento)
    qtd = int(qtd)
    if not math.isfinite(preco_cento) or preco_cento < 0.01 or qtd <= 0:
        return 0.0
    if qtd >= 100 or percentual == 0:
        return preco_cento if qtd == 100 else preco_cento * qtd / 100
    if isinstance(percentual, (int, float)) and not isinstance(percentual, bool) and 0 <= percentual <= 100 and percentual != 100 / 3:
        return (preco_cento / 100) * (qtd + (percentual / 100) * min(qtd, 0.6 * (100 - qtd)))
    if qtd <= 37:
        return preco_cento * qtd / 75
    return preco_cento * (25 + qtd) / 125


def _eh_aplique(item):
    return item.get("conta_como_doce") is False or ("conta_como_doce" not in item and str(item.get("produto", "")).strip().casefold() == "aplique")


def _eh_tematico(item):
    return item.get("tematico", str(item.get("produto", "")).strip().casefold() == "ninho temático") is True


def eh_personalizado_novo(item):
    return item.get("tipo") == "unitario" and item.get("preco_modo") == "personalizado" and _eh_tematico(item) and not _eh_aplique(item) and item.get("cobranca") != "Unidade"


def chave_grupo(item, indice):
    tema = str(item.get("projeto_id") or item.get("detalhes") or "")
    tema = re.sub(r"\s+", " ", tema.strip()).lower()
    return f"{tema}|{round(float(item.get('preco_cento', 0)), 2)}" if tema else f"#{indice}"


def brutos_personalizados(itens):
    """{índice: bruto} dos itens 'personalizado': total do grupo rateado entre as linhas, com a última absorvendo o arredondamento."""
    grupos = {}
    for n, item in enumerate(itens):
        if eh_personalizado_novo(item) and int(item.get("qtd", 0)) > 0:
            grupos.setdefault(chave_grupo(item, n), []).append(n)
    saida = {}
    for idx in grupos.values():
        base = itens[idx[0]]
        q = sum(int(itens[n]["qtd"]) for n in idx)
        total = round(total_personalizado(base["preco_cento"], q, base.get("tabela_pers")), 2)
        acumulado = 0.0
        for posicao, n in enumerate(idx):
            parte = round(total - acumulado, 2) if posicao == len(idx) - 1 else round(total * int(itens[n]["qtd"]) / q, 2)
            acumulado += parte
            saida[n] = parte
    return saida


def tabela_do_banco(client):
    """(tabela, versão) da fonte única. SEM linha de configuração usa o padrão (o banco o aceita nesse caso). Erro de leitura ou tabela inválida
    PROPAGA: nunca cair silenciosamente no padrão, pois o banco exige a tabela ATUAL para itens novos."""
    resposta = client.table("docito_ajustes").select("valor").eq("chave", "precificacao_pers").limit(1).execute()
    linhas = resposta.data or []
    if not linhas:
        return TABELA_PADRAO, 0
    valor = linhas[0].get("valor") or {}
    tabela = valor.get("tabela")
    if not tabela:
        return TABELA_PADRAO, int(valor.get("versao") or 0)   # linha sem tabela = padrão (o banco faz o mesmo)
    if validar_tabela(tabela):
        raise ValueError("A tabela de precificação dos personalizados no banco está inválida.")
    return tuple(float(x) for x in tabela), int(valor.get("versao") or 0)
