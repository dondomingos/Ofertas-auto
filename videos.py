"""Gera vídeos narrados das ofertas aprovadas e manda para o seu Telegram.

Fluxo:
  1. Lê o canal: toda oferta que você encaminhou para lá vira "aprovada".
  2. Para cada aprovada ainda sem vídeo: roteiro -> narração -> vídeo.
  3. Envia o vídeo e a legenda pronta para o seu chat privado.

MODO=teste pega o produto mais bem avaliado de uma busca na Shopee,
só para ver como o vídeo fica (não depende de aprovação).
"""

import os
import sys
from pathlib import Path

import requests

import aprovacao
import db
import roteiro
from shopee import ShopeeAPI

MAX_VIDEOS_POR_EXECUCAO = 3
SAIDA = Path(__file__).parent / "saida"


def enviar_video(token: str, chat: str, arquivo: Path, legenda: str) -> None:
    with open(arquivo, "rb") as fh:
        r = requests.post(
            f"https://api.telegram.org/bot{token.strip()}/sendVideo",
            data={"chat_id": chat.strip(), "caption": legenda[:1024], "supports_streaming": "true"},
            files={"video": (arquivo.name, fh, "video/mp4")},
            timeout=180,
        )
    if not r.ok:
        raise RuntimeError(f"Telegram recusou o vídeo ({r.status_code}): {r.text[:200]}")


def produto_teste() -> dict:
    import random
    import time
    api = ShopeeAPI(os.environ["SHOPEE_APP_ID"], os.environ["SHOPEE_SECRET"])
    palavras = ["compressor ar portatil pneu", "aspirador automotivo", "suporte celular carro",
                "carregador veicular", "camera de re"]
    random.shuffle(palavras)
    for palavra in palavras:
        try:
            itens = [p for p in api.buscar(palavra, 20) if p["imagem"] and p["avaliacao"] >= 4.6]
        except Exception as e:
            print(f"[aviso] busca '{palavra}' falhou: {str(e)[:80]}")
            time.sleep(5)
            continue
        if itens:
            itens.sort(key=lambda p: p["vendas"], reverse=True)
            return itens[0]
    raise RuntimeError("A Shopee não respondeu em nenhuma busca de teste.")


def produtos_desafio(n: int = 2) -> list[dict]:
    """Produtos baratos, bem avaliados e muito vendidos: compra por impulso."""
    import random
    import time
    import config
    api = ShopeeAPI(os.environ["SHOPEE_APP_ID"], os.environ["SHOPEE_SECRET"])
    palavras = list(config.PALAVRAS_CHAVE)
    random.shuffle(palavras)
    con = db.conectar()
    vistos, bons = set(), []
    for palavra in palavras[:10]:
        try:
            for p in api.buscar(palavra, 20):
                if (p["id"] in vistos or not p["imagem"] or p["preco"] > 50 or p["preco"] < 12
                        or p["avaliacao"] < 4.7 or p["vendas"] < 500):
                    continue
                if con.execute("SELECT 1 FROM posts WHERE produto_id = ? AND destino = 'tiktok'",
                               (p["id"],)).fetchone():
                    continue
                vistos.add(p["id"])
                bons.append(p)
        except Exception as e:
            print(f"[aviso] busca '{palavra}' falhou: {str(e)[:80]}")
        time.sleep(2.5)
    bons.sort(key=lambda p: (p["vendas"] * p["avaliacao"] * (1 + p["comissao"])), reverse=True)
    escolhidos, palavras_usadas = [], set()
    for p in bons:  # variedade: um produto por palavra-chave
        if p["palavra"] not in palavras_usadas:
            escolhidos.append(p)
            palavras_usadas.add(p["palavra"])
        if len(escolhidos) == n:
            break
    con.close()
    return escolhidos


def _gh_headers() -> dict:
    t = os.getenv("GITHUB_TOKEN")
    return {"Authorization": f"Bearer {t}"} if t else {}


def _listar_videos() -> list[dict]:
    r = requests.get(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/contents/?ref=videos",
                     headers=_gh_headers(), timeout=30)
    r.raise_for_status()
    return r.json()


def publicar_no_canal(token: str) -> None:
    """Publica no canal do Telegram as ofertas do último lote do desafio
    (o 'link na bio' do TikTok leva para o canal) e registra no banco."""
    from telegram_bot import Telegram, formatar_post
    canal = os.getenv("TELEGRAM_CANAL", "").strip()
    if not canal:
        sys.exit("Falta o Secret TELEGRAM_CANAL.")
    base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/videos/"
    indices = sorted(a["name"] for a in _listar_videos() if a["name"].startswith("indice_"))
    itens = requests.get(base + indices[-1], timeout=30).json()
    con = db.conectar()
    tg = Telegram(token)
    for it in itens:
        p = {"nome": it["nome"], "preco": it["preco"], "link": it["link"], "loja": "Shopee",
             "desconto_loja": 0, "avaliacao": 0, "vendas": 0}
        tg.enviar(canal, formatar_post(p, ""))
        db.registrar_post(con, it["produto_id"], it["preco"], "canal")
        db.registrar_post(con, it["produto_id"], it["preco"], "tiktok")
        print(f"Publicado no canal: {it['nome'][:60]}")
    con.commit()
    con.close()


def montar_vitrine_inicial() -> None:
    """Primeira carga da vitrine: produtos já publicados no TikTok + os 5 da página antiga."""
    import time
    import vitrine
    api = ShopeeAPI(os.environ["SHOPEE_APP_ID"], os.environ["SHOPEE_SECRET"])
    base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/videos/"
    lst = _listar_videos()
    publicados = []
    for nome_idx in sorted(a["name"] for a in lst if a["name"].startswith("indice_")):
        for it in requests.get(base + nome_idx, timeout=30).json():
            if it["produto_id"] not in [x["produto_id"] for x in publicados]:
                publicados.append(it)
    antigos = ["câmera veicular espelho retrovisor dupla lente", "compressor ar portatil sem fio kodi m6",
               "lavadora alta pressão vonder lav 1600", "central multimidia e-tech light 9",
               "auxiliar de partida 4 em 1 compressor 150 psi"]
    novos = []

    def buscar(termo):
        for _ in range(3):
            try:
                return api.buscar(termo, 20)
            except Exception as e:
                print(f"[aviso] busca '{termo[:40]}' falhou: {str(e)[:60]}")
                time.sleep(5)
        return []

    for termo in antigos:  # do mais antigo ao mais novo (o último fica no topo)
        res = [p for p in buscar(termo) if p["avaliacao"] >= 4.5 and p["imagem"]]
        res.sort(key=lambda p: p["vendas"], reverse=True)
        if res:
            novos.append(res[0])
            print(f"Vitrine: {res[0]['nome'][:60]} R$ {res[0]['preco']}")
        time.sleep(2.5)
    for it in publicados:
        res = buscar(it["nome"][:60])
        achado = next((p for p in res if p["id"] == it["produto_id"]), None)
        if not achado:
            achado = {"id": it["produto_id"], "nome": it["nome"], "preco": it["preco"],
                      "avaliacao": 0, "vendas": 0, "imagem": "", "link": it["link"]}
        achado["link"] = it["link"]
        novos.append(achado)
        print(f"Vitrine: {achado['nome'][:60]} R$ {achado['preco']}")
        time.sleep(2.5)
    vitrine.adicionar(novos)


def processar_clipes(con, token: str, admin: str) -> list[dict]:
    """Clipes de IA enviados ao bot -> post final com gancho, preço e chamada."""
    import clipe as montador
    import vitrine
    import json as _json
    itens = {i["numero"]: i for i in vitrine.carregar()}
    feitos = []
    fila = aprovacao.pegar_clipes(con)
    # Clipes deixados direto na pasta entrada/ do repositório (nome: <número>_qualquer.mp4)
    entrada = Path(__file__).parent / "entrada"
    for arq_e in sorted(entrada.glob("*.mp4")) if entrada.exists() else []:
        num = arq_e.name.split("_", 1)[0]
        if num.isdigit():
            fila.append({"arquivo_local": str(arq_e), "numero": int(num), "tamanho": 0})
    for c in fila:
        it = itens.get(c["numero"])
        if not it:
            enviar_texto(token, admin, f"⚠️ Recebi um vídeo, mas não achei o produto Nº {c['numero']} na vitrine. "
                                       "Reenvie com o número certo na legenda.")
            continue
        if c.get("tamanho", 0) > 20 * 1024 * 1024:
            enviar_texto(token, admin, "⚠️ O vídeo passou de 20 MB, limite do Telegram para bots. "
                                       "Envie como vídeo comum (comprimido), não como arquivo.")
            continue
        p = {"id": it["id"], "nome": it["nome"], "preco": it["preco"], "avaliacao": it["nota"],
             "vendas": it["vendas"], "imagem": it["imagem"], "link": it["link"], "palavra": "",
             "comissao": 0, "desconto_loja": 0}
        try:
            bruto = SAIDA / f"bruto_{it['numero']}.mp4"
            if c.get("arquivo_local"):
                import shutil
                shutil.move(c["arquivo_local"], bruto)
            else:
                aprovacao.baixar_arquivo(token, c["file_id"], bruto)
            r = roteiro.gerar(p)
            arq = SAIDA / f"clipe_{it['numero']}_{int(__import__('time').time())}.mp4"
            montador.montar(bruto, p, r, arq)
            bruto.unlink(missing_ok=True)
            enviar_video(token, admin, arq, f"🎬 Clipe pronto: Nº {it['numero']}. Vai para o TikTok no próximo horário.")
            feitos.append({"arquivo": arq.name, "produto_id": p["id"], "nome": p["nome"], "preco": p["preco"],
                           "link": p["link"], "legenda": r["legenda"], "nome_curto": r.get("nome_curto", ""),
                           "tipo": "clipe_ia"})
            print(f"Clipe montado: {arq.name}")
        except Exception as e:
            print(f"[erro] clipe Nº {c['numero']}: {e}")
            enviar_texto(token, admin, f"⚠️ Não consegui montar o clipe Nº {c['numero']}: {str(e)[:150]}")
    return feitos


def enviar_texto(token: str, chat: str, texto: str) -> None:
    requests.post(f"https://api.telegram.org/bot{token.strip()}/sendMessage",
                  data={"chat_id": chat.strip(), "text": texto}, timeout=30)


def buscar_nicho() -> None:
    """Busca produtos por palavras-chave (env BUSCA, separadas por ';'), baixa as fotos
    e publica a seleção na branch videos (busca.json + fotos). Também adiciona à vitrine."""
    import json as _json
    import time
    import vitrine
    api = ShopeeAPI(os.environ["SHOPEE_APP_ID"], os.environ["SHOPEE_SECRET"])
    palavras = [p.strip() for p in os.getenv("BUSCA", "").split(";") if p.strip()]
    escolhidos, vistos = [], set()
    for palavra in palavras:
        res = []
        for _ in range(3):
            try:
                res = api.buscar(palavra, 30)
                break
            except Exception as e:
                print(f"[aviso] busca '{palavra}' falhou: {str(e)[:60]}")
                time.sleep(8)
        print(f"{palavra}: {len(res)} resultados")
        bons = [p for p in res if p["imagem"] and p["avaliacao"] >= 4.5 and p["vendas"] >= 30
                and 10 <= p["preco"] <= 250 and p["id"] not in vistos]
        bons.sort(key=lambda p: p["vendas"] * (1 + p["comissao"]), reverse=True)
        for p in bons[:2]:
            vistos.add(p["id"])
            try:
                r = requests.get(p["imagem"], timeout=30)
                r.raise_for_status()
                nome_img = f"busca_{p['id'].split(':')[1]}.jpg"
                (SAIDA / nome_img).write_bytes(r.content)
                p["arquivo_foto"] = nome_img
            except Exception as e:
                print(f"[aviso] foto falhou: {e}")
            escolhidos.append(p)
            print(f"{palavra[:28]:28} | R$ {p['preco']:>7.2f} | {p['avaliacao']} | {p['vendas']:>6} vend | "
                  f"{p['comissao']:.0%} | {p['nome'][:50]}")
        time.sleep(2.5)
    (SAIDA / "busca.json").write_text(_json.dumps(escolhidos, ensure_ascii=False, indent=1), "utf-8")
    vitrine.adicionar([p for i, p in enumerate(escolhidos) if i % 2 == 0])  # o melhor de cada busca


def main() -> None:
    from motion import gerar_video  # vídeo com motion design

    token, admin = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_ADMIN")
    if not token or not admin:
        sys.exit("Faltam os Secrets TELEGRAM_TOKEN e TELEGRAM_ADMIN.")
    SAIDA.mkdir(exist_ok=True)
    con = db.conectar()

    modo = os.getenv("MODO", "")
    if modo == "canal":
        publicar_no_canal(token)
        return
    if modo == "vitrine":
        montar_vitrine_inicial()
        return
    if modo == "busca":
        buscar_nicho()
        return
    if modo == "promo":
        import promo
        for tipo in ("carro", "caminhao"):
            try:
                promo.gerar(tipo, SAIDA / f"promo_{tipo}.mp4")
            except Exception as e:
                print(f"[erro] promo {tipo}: {e}")
        return
    if modo in ("clipes", "auto"):
        import json as _json
        novos = aprovacao.buscar_aprovados(con, token)  # lê o Telegram (aprovações + clipes)
        feitos = processar_clipes(con, token, admin)
        con.commit()
        if feitos or modo == "clipes":
            (SAIDA / "indice.json").write_text(_json.dumps(feitos, ensure_ascii=False, indent=2), "utf-8")
            con.close()
            return
        modo = "desafio"  # sem clipe na fila: segue com o vídeo padrão do desafio
    if modo == "teste":
        produtos = [produto_teste()]
        print(f"Modo teste: {produtos[0]['nome'][:70]}")
    elif modo == "desafio":
        from datetime import date
        if date.today().isoformat() > os.getenv("DESAFIO_ATE", "2027-01-05"):
            print("Desafio encerrado. Nada a fazer.")
            return
        produtos = produtos_desafio(int(os.getenv("QTD", "2")))
        print(f"Modo desafio: {len(produtos)} produtos")
    else:
        novos = aprovacao.buscar_aprovados(con, token)
        print(f"Aprovados agora pelo canal: {len(novos)}")
        ids = db.aprovados_sem_video(con, MAX_VIDEOS_POR_EXECUCAO)
        produtos = [p for p in (db.produto_por_id(con, i) for i in ids) if p]
        print(f"Vídeos a gerar: {len(produtos)}")

    import json
    indice = []
    for p in produtos:
        try:
            r = roteiro.gerar(p)
            arq = SAIDA / f"{p['id'].replace(':', '_')}.mp4"
            gerar_video(p, r, arq)
            legenda = (f"🎬 Vídeo pronto: {r.get('nome_curto', p['nome'][:40])}\n\n"
                       f"Legenda sugerida (copie ao postar):\n{r['legenda']}\n\n"
                       f"Link de afiliado: {p['link']}\n"
                       "Lembre de marcar como conteúdo de afiliado/IA ao postar.")
            enviar_video(token, admin, arq, legenda)
            if modo == "desafio" and os.getenv("TELEGRAM_CANAL"):
                from telegram_bot import Telegram, formatar_post
                try:
                    Telegram(token).enviar(os.environ["TELEGRAM_CANAL"].strip(), formatar_post(p, ""), p["imagem"])
                    db.registrar_post(con, p["id"], p["preco"], "canal")
                except Exception as e:
                    print(f"[erro] canal: {e}")
                db.registrar_post(con, p["id"], p["preco"], "tiktok")
                import vitrine
                vitrine.adicionar([p])
            indice.append({"arquivo": arq.name, "produto_id": p["id"], "nome": p["nome"],
                           "preco": p["preco"], "link": p["link"], "legenda": r["legenda"],
                           "nome_curto": r.get("nome_curto", "")})
            if modo not in ("teste", "desafio"):
                db.marcar_video_feito(con, p["id"])
            print(f"Enviado: {arq.name} ({arq.stat().st_size // 1024} KB)")
        except Exception as e:
            print(f"[erro] {p['id']}: {e}")
        con.commit()
    con.close()
    (SAIDA / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main()
