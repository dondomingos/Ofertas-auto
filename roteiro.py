"""Roteiro curto para o vídeo de cada produto.

Usa a API gratuita do Gemini se houver GEMINI_API_KEY; senão, um modelo fixo.
"""

import json
import os
import re

import requests

MODELO = os.getenv("GEMINI_MODELO", "gemini-flash-lite-latest")

PROMPT = """Você escreve roteiros de vídeos curtos (TikTok/Reels) para uma página
brasileira de achados automotivos chamada Turbo Raiz Brasil. Tom: direto,
animado, linguagem de quem curte carro, sem exagero e sem prometer o que o
produto não faz. Nunca diga que alguém comprou ou testou o produto.

Produto: {nome}
Veículo: {veiculo} (fale SÓ de {veiculo}; público: {publico})
Preço: R$ {preco}
Avaliação: {nota} estrelas, {vendas} vendidos

Responda APENAS com JSON neste formato:
{{
  "cenas": [
    {{"tela": "GANCHO EM ATÉ 5 PALAVRAS", "fala": "frase curta de gancho"}},
    {{"tela": "BENEFÍCIO 1 CURTO", "fala": "uma frase explicando"}},
    {{"tela": "BENEFÍCIO 2 CURTO", "fala": "uma frase explicando"}},
    {{"tela": "PREÇO", "fala": "frase falando o preço"}},   <- escreva exatamente PREÇO aqui
    {{"tela": "LINK NA BIO", "fala": "chamada final curta"}}
  ],
  "legenda": "legenda do post com 1 emoji, pergunta para engajar e 5 hashtags",
  "nome_curto": "nome do produto em até 4 palavras"
}}
Cada "fala" com no máximo 14 palavras. "tela" sempre em MAIÚSCULAS."""


MOTO = ("moto", "motociclista", "motoqueiro", "motoboy", "capacete", "bau", "baú", "viseira", "bike")


def veiculo(p: dict) -> str:
    """'moto' ou 'carro', pelo nome do produto e pela palavra-chave da busca."""
    texto = f"{p.get('nome', '')} {p.get('palavra', '')}".lower()
    return "moto" if any(x in texto for x in MOTO) else "carro"


def _preco_br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def modelo_fixo(p: dict) -> dict:
    nome = re.sub(r"\s+", " ", p["nome"]).strip()
    curto = " ".join(nome.split()[:4])
    preco = _preco_br(p["preco"])
    if veiculo(p) == "moto":
        gancho = {"tela": "ACHADO PRA QUEM ANDA DE MOTO", "fala": "Quem anda de moto precisa conhecer esse achado."}
        tag = "#moto #motoboy #acessoriosmoto"
    else:
        gancho = {"tela": "ACHADO PRO SEU CARRO", "fala": "Olha esse achado que todo carro deveria ter."}
        tag = "#carro #acessoriosautomotivos"
    return {
        "cenas": [
            gancho,
            {"tela": curto.upper(), "fala": f"{curto}, com nota {str(round(p['avaliacao'], 1)).replace('.', ',')} na Shopee."},
            {"tela": f"{p['vendas']:,} VENDIDOS".replace(",", "."), "fala": "Já tem muita gente usando no dia a dia."},
            {"tela": f"R$ {preco}", "fala": f"E sai por só {preco} reais."},
            {"tela": "LINK NA BIO", "fala": "O link tá na bio. Corre que o preço muda."},
        ],
        "legenda": f"{'🏍️' if veiculo(p) == 'moto' else '🚗'} {curto} por R$ {preco}. Você usaria? Link na bio. "
                   f"#achadosshopee {tag} #turboraiz #linkdeafiliado",
        "nome_curto": curto,
    }


_candidatos = None


def _candidatos_modelo(chave: str) -> list[str]:
    """Lista de modelos a tentar, do preferido ao reserva."""
    global _candidatos
    if _candidatos is not None:
        return _candidatos
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params={"key": chave, "pageSize": 200}, timeout=30)
        r.raise_for_status()
        nomes = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as e:
        print(f"[aviso] não consegui listar os modelos do Gemini ({e}).")
        nomes = []
    preferidos = [MODELO, "gemini-flash-lite-latest", "gemini-flash-latest"]
    estaveis = [n for n in nomes if n.startswith("gemini") and not any(
        x in n for x in ("preview", "exp", "tts", "image", "live", "embedding"))]
    lite = sorted([n for n in estaveis if "flash-lite" in n], reverse=True)
    flash = sorted([n for n in estaveis if "flash" in n and "lite" not in n], reverse=True)
    ordem = []
    for n in preferidos + lite + flash:
        if n not in ordem and (not nomes or n in nomes):
            ordem.append(n)
    _candidatos = ordem[:5] or [MODELO]
    return _candidatos


def gerar(p: dict) -> dict:
    chave = os.getenv("GEMINI_API_KEY")
    if not chave:
        return modelo_fixo(p)
    v = veiculo(p)
    publico = "motociclistas e motoboys" if v == "moto" else "quem tem carro"
    prompt = PROMPT.format(nome=p["nome"], veiculo=v, publico=publico, preco=_preco_br(p["preco"]),
                           nota=f"{p['avaliacao']:.1f}", vendas=p["vendas"])
    for modelo in _candidatos_modelo(chave.strip()):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                params={"key": chave.strip()},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}},
                timeout=60,
            )
            if r.status_code == 404:
                print(f"[aviso] modelo {modelo} indisponível; tentando outro.")
                continue
            if not r.ok:
                raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
            texto = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            dados = json.loads(texto)
            assert len(dados["cenas"]) >= 3
            # O preço na tela sempre vem do dado real, nunca da IA, e a
            # penúltima cena é sempre a do preço (carimbo animado).
            for c in dados["cenas"]:
                if "PREÇO" in c["tela"].upper() or "R$" in c["tela"] or "REAIS" in c["tela"].upper():
                    c["tela"] = f"R$ {_preco_br(p['preco'])}"
            if not any(c["tela"].startswith("R$") for c in dados["cenas"]):
                dados["cenas"][-2]["tela"] = f"R$ {_preco_br(p['preco'])}"
            print(f"Roteiro escrito pelo Gemini ({modelo}).")
            return dados
        except Exception as e:
            print(f"[aviso] Gemini falhou com {modelo} ({str(e)[:150]}).")
            break
    print("[aviso] usando roteiro padrão.")
    return modelo_fixo(p)
