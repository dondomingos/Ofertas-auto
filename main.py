"""Bot de ofertas automotivas: coleta, pontua e publica no Telegram.

Variáveis de ambiente (cadastradas como Secrets no GitHub):
  SHOPEE_APP_ID, SHOPEE_SECRET      credenciais da Shopee Affiliate Open API
  TELEGRAM_TOKEN                    token do bot (BotFather)
  TELEGRAM_CANAL                    @nome_do_canal ou id do canal
  TELEGRAM_ADMIN                    id do seu chat privado (para revisões)

Opções:
  FONTE=shopee | amostra            "amostra" usa dados de teste (não precisa da Shopee)
  MODO_TESTE=1                      não publica nada, só mostra no log
"""

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import db
import score
from shopee import ShopeeAPI, normalizar
from telegram_bot import Telegram, formatar_post

BRT = timezone(timedelta(hours=-3))


def coletar(fonte: str) -> list[dict]:
    if fonte == "amostra":
        bruto = json.loads((Path(__file__).parent / "data" / "amostra.json").read_text("utf-8"))
        return [normalizar(n, "amostra") for n in bruto]

    app_id, secret = os.getenv("SHOPEE_APP_ID"), os.getenv("SHOPEE_SECRET")
    if not app_id or not secret:
        # Sai sem erro para o agendamento não ficar falhando antes da API ser liberada.
        print("Secrets SHOPEE_APP_ID e SHOPEE_SECRET ainda não cadastrados. Nada a fazer.")
        return []
    api = ShopeeAPI(app_id, secret)
    produtos = {}
    for palavra in config.PALAVRAS_CHAVE:
        try:
            for p in api.buscar(palavra, config.PRODUTOS_POR_BUSCA):
                produtos.setdefault(p["id"], p)
        except Exception as e:  # uma busca com erro não derruba as outras
            print(f"[aviso] busca '{palavra}' falhou: {e}")
        time.sleep(2.5)  # espaça as buscas para evitar o erro 10000
    return list(produtos.values())


def pode_repostar(con, p: dict) -> bool:
    anterior = db.ultimo_post(con, p["id"], config.DIAS_SEM_REPETIR)
    if not anterior:
        return True
    preco_antes = anterior[0]
    return p["preco"] <= preco_antes * (1 - config.QUEDA_PARA_REPOSTAR)


def main() -> None:
    fonte = os.getenv("FONTE", "shopee").lower()
    teste = os.getenv("MODO_TESTE", "0") == "1"
    con = db.conectar(":memory:" if fonte == "amostra" else db.CAMINHO)

    produtos = coletar(fonte)
    print(f"Coletados: {len(produtos)} produtos únicos (fonte: {fonte})")

    candidatos = []
    for p in produtos:
        if not score.passa_filtros(p):
            continue
        menor = db.menor_preco_anterior(con, p["id"], config.DIAS_HISTORICO)
        pts, motivo = score.calcular(p, menor)
        if pts >= config.SCORE_REVISAO and pode_repostar(con, p):
            candidatos.append((pts, motivo, p))
    # Registra os preços depois de pontuar, para comparar com o histórico anterior.
    for p in produtos:
        if p["preco"] > 0:
            db.registrar_preco(con, p["id"], p["preco"])

    candidatos.sort(key=lambda c: c[0], reverse=True)
    hoje_brt = datetime.now(BRT)
    revisar_tudo = bool(config.REVISAR_TUDO_ATE) and hoje_brt.strftime("%Y-%m-%d") <= config.REVISAR_TUDO_ATE
    if revisar_tudo:
        print(f"Período de revisão total (até {config.REVISAR_TUDO_ATE}): nada vai direto para o canal.")
        auto = []
        fila_revisao = candidatos
    else:
        auto = [c for c in candidatos if c[0] >= config.SCORE_AUTO][: config.MAX_POSTS_POR_EXECUCAO]
        fila_revisao = [c for c in candidatos if c[0] < config.SCORE_AUTO]
    inicio_dia = hoje_brt.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    restantes_hoje = max(0, config.MAX_REVISOES_POR_DIA - db.contar_hoje(con, "revisao", inicio_dia))
    revisar = fila_revisao[: min(config.MAX_REVISOES_POR_EXECUCAO, restantes_hoje)]
    print(f"Ofertas boas: {len(candidatos)} | postar: {len(auto)} | revisar: {len(revisar)}")

    hora = datetime.now(BRT).hour
    dentro_horario = config.HORA_INICIO_POSTS <= hora < config.HORA_FIM_POSTS
    if not dentro_horario:
        print(f"Fora do horário de posts ({hora}h). Só coletei preços.")

    tg = None
    if not teste and dentro_horario and (auto or revisar):
        token = os.getenv("TELEGRAM_TOKEN")
        if token and (os.getenv("TELEGRAM_CANAL") or fonte == "amostra"):
            tg = Telegram(token)
        else:
            print("[aviso] Secrets do Telegram não cadastrados: nada foi publicado.")

    canal, admin = os.getenv("TELEGRAM_CANAL"), os.getenv("TELEGRAM_ADMIN")
    if fonte == "amostra":
        # Dados de teste nunca vão para o canal público: só para o seu chat.
        canal = admin
        if tg and not admin:
            print("[aviso] Para testar com a amostra, cadastre o Secret TELEGRAM_ADMIN.")
            tg = None
    for pts, motivo, p in auto:
        texto = formatar_post(p, motivo)
        print(f"\n[POSTAR score {pts}] {motivo}\n{texto}")
        if tg and canal:
            try:
                tg.enviar(canal.strip(), texto, p["imagem"])
                db.registrar_post(con, p["id"], p["preco"], "canal")
                db.salvar_produto(con, p)
                db.marcar_aprovado(con, p["id"])
            except Exception as e:
                print(f"[erro] {e}")
            time.sleep(3)

    for pts, motivo, p in revisar:
        com = p["preco"] * p["comissao"]
        valor = f"{com:.2f}".replace(".", ",")
        # 1) o post limpo, pronto para encaminhar ao canal
        texto = formatar_post(p, motivo)
        # 2) uma nota só para você, que não deve ser encaminhada
        nota = (f"👆 <b>Para revisar</b> · score {pts} ({motivo})\n"
                f"💰 Comissão estimada: R$ {valor} ({p['comissao']:.0%}) por venda\n"
                "Gostou? Encaminhe só o post de cima para o canal.")
        print(f"\n[REVISAR score {pts}] {motivo} | {p['nome'][:60]}")
        if tg and admin:
            try:
                tg.enviar(admin.strip(), texto, p["imagem"])
                tg.enviar(admin.strip(), nota)
                db.registrar_post(con, p["id"], p["preco"], "revisao")
                db.salvar_produto(con, p)
            except Exception as e:
                print(f"[erro] {e}")

    db.limpar_antigos(con, config.DIAS_HISTORICO)
    con.commit()
    con.close()


if __name__ == "__main__":
    main()
