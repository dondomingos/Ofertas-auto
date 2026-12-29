"""Envio de posts para o Telegram."""

import html

import requests


def formatar_post(p: dict, motivo: str) -> str:
    nome = html.escape(p["nome"][:120])
    preco = f"R$ {p['preco']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    linhas = [f"🚗 <b>{nome}</b>", ""]
    linhas.append(f"🔥 <b>{preco}</b>")
    if p["desconto_loja"]:
        linhas.append(f"🏷️ {p['desconto_loja']}% de desconto")
    if p["avaliacao"]:
        linhas.append(f"⭐ {p['avaliacao']:.1f} · {p['vendas']:,} vendidos".replace(",", "."))
    linhas += ["", f"🛒 <a href=\"{html.escape(p['link'])}\">Comprar na {p['loja']}</a>"]
    linhas += ["", "<i>Link de afiliado. Preço sujeito a alteração.</i>"]
    return "\n".join(linhas)


class Telegram:
    def __init__(self, token: str):
        token = token.strip().strip('"').strip("'")
        if token.lower().startswith("bot"):
            token = token[3:]
        self.base = f"https://api.telegram.org/bot{token}"

    def enviar(self, chat_id: str, texto: str, imagem: str = "") -> None:
        if imagem:
            r = requests.post(
                f"{self.base}/sendPhoto",
                data={"chat_id": chat_id, "photo": imagem, "caption": texto[:1024], "parse_mode": "HTML"},
                timeout=30,
            )
            if r.ok:
                return
        # Sem imagem ou falha na imagem: envia só o texto.
        r = requests.post(
            f"{self.base}/sendMessage",
            data={"chat_id": chat_id, "text": texto, "parse_mode": "HTML", "disable_web_page_preview": False},
            timeout=30,
        )
        if not r.ok:
            dica = {
                404: "token inválido: confira o TELEGRAM_TOKEN (formato 123456789:AA...)",
                400: "chat não encontrado: confira o id/@canal e se você tocou em Iniciar no bot",
                403: "o bot não pode falar nesse chat: inicie a conversa ou torne-o admin do canal",
            }.get(r.status_code, "")
            raise RuntimeError(f"Telegram recusou o envio ({r.status_code}) {dica} | {r.text[:150]}")
