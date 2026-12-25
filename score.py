"""Filtros e pontuação das ofertas."""

import math

import config


def passa_filtros(p: dict) -> bool:
    nome = p["nome"].lower()
    if not p["link"] or not p["nome"]:
        return False
    if any(x in nome for x in config.PALAVRAS_EXCLUIDAS):
        return False
    if not (config.PRECO_MINIMO <= p["preco"] <= config.PRECO_MAXIMO):
        return False
    if p["avaliacao"] and p["avaliacao"] < config.AVALIACAO_MINIMA:
        return False
    if p["vendas"] < config.VENDAS_MINIMAS:
        return False
    return True


def desconto_real(preco: float, menor_anterior: float | None) -> float | None:
    """Quanto o preço atual está abaixo do menor preço já visto (0 a 1).

    Retorna None se ainda não há histórico do produto.
    """
    if not menor_anterior:
        return None
    return max(0.0, (menor_anterior - preco) / menor_anterior)


def calcular(p: dict, menor_anterior: float | None) -> tuple[int, str]:
    """Retorna (score 0-100, motivo resumido)."""
    real = desconto_real(p["preco"], menor_anterior)

    if real is None:
        # Sem histórico: confia parcialmente no desconto anunciado pela loja.
        pts_desc = min(p["desconto_loja"], 60) / 60 * 30
        motivo = f"{p['desconto_loja']}% off anunciado (sem histórico ainda)"
    elif real > 0:
        # Menor preço já visto: o sinal mais forte.
        pts_desc = 25 + min(real, 0.30) / 0.30 * 25
        motivo = f"menor preço em {config.DIAS_HISTORICO} dias (-{real:.0%})"
    else:
        pts_desc = 0
        motivo = "preço não está abaixo do histórico"

    pts_aval = max(0.0, (p["avaliacao"] - 4.0)) / 1.0 * 15 if p["avaliacao"] else 5
    pts_vendas = min(math.log10(max(p["vendas"], 1)) / 4, 1) * 20  # 10 mil vendas = máximo
    pts_comissao = min(p["comissao"], 0.15) / 0.15 * 15

    score = round(pts_desc + pts_aval + pts_vendas + pts_comissao)
    return min(score, 100), motivo
