"""Roteiro curto para o vídeo de cada produto.

Usa a API gratuita do Gemini se houver GEMINI_API_KEY; senão, um modelo fixo.
"""

import json
import os
import re

import requests

MODELO = os.getenv("GEMINI_MODELO", "gemini-2.5-flash-lite")

PROMPT = """Você escreve roteiros de vídeos curtos (TikTok/Reels) para uma página
brasileira de achados automotivos chamada Turbo Raiz Brasil. Tom: direto,
animado, linguagem de quem curte carro, sem exagero e sem prometer o que o
produto não faz. Nunca diga que alguém comprou ou testou o produto.

Produto: {nome}
Preço: R$ {preco}
Avaliação: {nota} estrelas, {vendas} vendidos

Responda APENAS com JSON neste formato:
{{
  "cenas": [
    {{"tela": "GANCHO EM ATÉ 5 PALAVRAS", "fala": "frase curta de gancho"}},
    {{"tela": "BENEFÍCIO 1 CURTO", "fala": "uma frase explicando"}},
    {{"tela": "BENEFÍCIO 2 CURTO", "fala": "uma frase explicando"}},
    {{"tela": "PREÇO", "fala": "frase falando o preço"}},
    {{"tela": "LINK NA BIO", "fala": "chamada final curta"}}
  ],
  "legenda": "legenda do post com 1 emoji, pergunta para engajar e 5 hashtags",
  "nome_curto": "nome do produto em até 4 palavras"
}}
Cada "fala" com no máximo 14 palavras. "tela" sempre em MAIÚSCULAS."""


def _preco_br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def modelo_fixo(p: dict) -> dict:
    nome = re.sub(r"\s+", " ", p["nome"]).strip()
    curto = " ".join(nome.split()[:4])
    preco = _preco_br(p["preco"])
    return {
        "cenas": [
            {"tela": "ACHADO PRO SEU CARRO", "fala": "Olha esse achado que todo carro deveria ter."},
            {"tela": curto.upper(), "fala": f"{curto}, com nota {str(round(p['avaliacao'], 1)).replace('.', ',')} na Shopee."},
            {"tela": f"{p['vendas']:,} VENDIDOS".replace(",", "."), "fala": "Já tem muita gente usando no dia a dia."},
            {"tela": f"R$ {preco}", "fala": f"E sai por só {preco} reais."},
            {"tela": "LINK NA BIO", "fala": "O link tá na bio. Corre que o preço muda."},
        ],
        "legenda": f"🚗 {curto} por R$ {preco}. Você usaria? Link na bio. "
                   "#achadosshopee #acessoriosautomotivos #carro #turboraiz #linkdeafiliado",
        "nome_curto": curto,
    }


def gerar(p: dict) -> dict:
    chave = os.getenv("GEMINI_API_KEY")
    if not chave:
        return modelo_fixo(p)
    prompt = PROMPT.format(nome=p["nome"], preco=_preco_br(p["preco"]),
                           nota=f"{p['avaliacao']:.1f}", vendas=p["vendas"])
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODELO}:generateContent",
            params={"key": chave},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}},
            timeout=60,
        )
        r.raise_for_status()
        texto = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        dados = json.loads(texto)
        assert len(dados["cenas"]) >= 3
        # O preço na tela sempre vem do dado real, nunca da IA.
        for c in dados["cenas"]:
            if "PREÇO" in c["tela"].upper() or "R$" in c["tela"]:
                c["tela"] = f"R$ {_preco_br(p['preco'])}"
        return dados
    except Exception as e:
        print(f"[aviso] Gemini falhou ({e}); usando roteiro padrão.")
        return modelo_fixo(p)
