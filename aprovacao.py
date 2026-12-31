"""Detecta quais ofertas você aprovou encaminhando-as para o canal.

O bot é administrador do canal, então recebe cada post publicado lá.
Qualquer link da Shopee que aparecer num post do canal e que o bot já
conheça (porque te mandou para revisão) é marcado como aprovado.
"""

import json
import os
import re

import requests

import db

LINK_RE = re.compile(r"https?://s\.shopee\.com\.br/\S+")


def _links_da_mensagem(msg: dict) -> set[str]:
    links = set()
    for campo_txt, campo_ent in (("text", "entities"), ("caption", "caption_entities")):
        texto = msg.get(campo_txt) or ""
        links.update(LINK_RE.findall(texto))
        for ent in msg.get(campo_ent) or []:
            if ent.get("type") == "text_link" and ent.get("url"):
                links.add(ent["url"])
            elif ent.get("type") == "url":
                links.add(texto[ent["offset"]: ent["offset"] + ent["length"]])
    return {l.rstrip(").,") for l in links}


def buscar_aprovados(con, token: str) -> list[str]:
    """Lê os posts novos do canal e devolve os ids dos produtos recém-aprovados."""
    base = f"https://api.telegram.org/bot{token.strip()}"
    offset = int(db.ler_estado(con, "telegram_offset", 0))
    r = requests.get(
        f"{base}/getUpdates",
        params={"offset": offset, "timeout": 0, "allowed_updates": '["channel_post","message"]'},
        timeout=30,
    )
    r.raise_for_status()
    novos = []
    for upd in r.json().get("result", []):
        offset = max(offset, upd["update_id"] + 1)
        priv = upd.get("message")
        if priv:
            _guardar_clipe(con, priv)
            continue
        msg = upd.get("channel_post")
        if not msg:
            continue
        for link in _links_da_mensagem(msg):
            p = db.produto_por_link(con, link)
            if p and db.marcar_aprovado(con, p["id"]):
                novos.append(p["id"])
    db.gravar_estado(con, "telegram_offset", offset)
    return novos


def _guardar_clipe(con, msg: dict) -> None:
    """Vídeo enviado por você ao bot, com o número do produto na legenda -> fila de clipes."""
    admin = (os.getenv("TELEGRAM_ADMIN") or "").strip()
    if str(msg.get("chat", {}).get("id")) != admin:
        return
    arq = msg.get("video") or msg.get("animation")
    doc = msg.get("document") or {}
    if not arq and str(doc.get("mime_type", "")).startswith("video/"):
        arq = doc
    if not arq:
        return
    numeros = re.findall(r"\d+", msg.get("caption") or "")
    fila = json.loads(db.ler_estado(con, "clipes", "[]"))
    fila.append({"file_id": arq["file_id"], "numero": int(numeros[0]) if numeros else None,
                 "tamanho": arq.get("file_size", 0)})
    db.gravar_estado(con, "clipes", json.dumps(fila))


def pegar_clipes(con) -> list[dict]:
    fila = json.loads(db.ler_estado(con, "clipes", "[]"))
    db.gravar_estado(con, "clipes", "[]")
    return fila


def baixar_arquivo(token: str, file_id: str, destino) -> None:
    base = f"https://api.telegram.org/bot{token.strip()}"
    r = requests.get(f"{base}/getFile", params={"file_id": file_id}, timeout=30)
    r.raise_for_status()
    caminho = r.json()["result"]["file_path"]
    with requests.get(f"https://api.telegram.org/file/bot{token.strip()}/{caminho}", stream=True, timeout=120) as d:
        d.raise_for_status()
        with open(destino, "wb") as fh:
            for parte in d.iter_content(1 << 16):
                fh.write(parte)
