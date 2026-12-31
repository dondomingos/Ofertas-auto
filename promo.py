"""Vídeos narrados de divulgação do canal do Telegram (1080x1920).

Uso: python promo.py carro|caminhao  -> saida/promo_<tipo>.mp4
Cada trecho dura o tempo da narração (com um mínimo), sem efeitos de ruído.
"""
import io
import json
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageOps

import motion as m
import video as base

W, H, FPS, SR = 1080, 1920, 30, 44100
Y, BR, CINZA = m.Y, m.BR, (175, 175, 175)
RAIZ = Path(__file__).parent
LINK = "t.me/turboraizachados"
CANAL_NOME = "Turbo Raiz | Achados Auto"
RAW = "https://raw.githubusercontent.com/dondomingos/Ofertas-auto/videos/"


def imagem(url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")


def preco_br(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def config(tipo):
    if tipo == "caminhao":
        prods = [("VENTILADOR 12V/24V", 56.99, RAW + "busca_22198346213.jpg"),
                 ("SUPORTE DE CELULAR 360º", 11.99, RAW + "busca_58200721966.jpg"),
                 ("LUZ LED DE TETO 24V", 29.98, RAW + "busca_23397268705.jpg"),
                 ("GANCHO DE REDE P/ CABINE", 67.99, RAW + "busca_22394280982.jpg")]
        return dict(
            story=True, hora="05:30", topo_cards="ACHADOS PRA BOLEIA", prods=prods,
            gancho=("CAMINHONEIRO,", "SUA BOLEIA MERECE ISSO"),
            cta=("OFERTAS PRA ESTRADA", "TODO DIA NO TELEGRAM"),
            itens=["Achados pra caminhão e boleia", "Preço baixo na Shopee", "Canal grátis, é só entrar"],
            falas=dict(
                gancho="Caminhoneiro, sua boleia merece isso.",
                cards="Ventilador doze e vinte e quatro volts, suporte de celular, luz de LED pra cabine e gancho de rede. Tudo com preço de achado.",
                fone="E o melhor: as ofertas chegam direto no seu celular.",
                cta="Entra no nosso canal do Telegram. É grátis. Toca no link e vem."))
    itens_v = json.loads((RAIZ / "data" / "vitrine.json").read_text("utf-8"))
    caminhao = ("caminh", "cabine", "24v", "teto", "kombi")
    escolha = [i for i in itens_v if i.get("imagem") and not any(x in i["nome"].lower() for x in caminhao)][:4]
    curtos = {"Cera": "CERA DE CARNAÚBA", "Capa": "CAPA DE CHUVA MOTO", "Fone": "FONE PRA CAPACETE",
              "TORVULIN": "AUXILIAR DE PARTIDA", "Central": "CENTRAL MULTIMÍDIA", "Lavadora": "LAVADORA",
              "Retrovisor": "CÂMERA RETROVISOR",
              "KIT led": "FAROL DE MILHA LED", "Barra de Luz": "LUZ LED DE TETO", "Suporte De Celular": "SUPORTE DE CELULAR",
              "Ventilador": "VENTILADOR 12V/24V", "Carregador": "CARREGADOR VEICULAR", "Par Gancho": "GANCHO DE REDE"}
    prods = [(next((v for k, v in curtos.items() if i["nome"].startswith(k)), " ".join(i["nome"].split()[:3]).upper()),
              i["preco"], i["imagem"]) for i in escolha]
    return dict(
        story=False, hora="19:47", topo_cards="ACHADOS DE HOJE", prods=prods,
        gancho=("PARA DE PAGAR CARO", "NO SEU CARRO E NA SUA MOTO"),
        cta=("ENTRA NO CANAL", "DE OFERTAS NO TELEGRAM"),
        itens=["Achados automotivos todo dia", "Carro e moto", "Grátis, é só entrar"],
        falas=dict(
            gancho="Para de pagar caro no seu carro e na sua moto.",
            cards="Todo dia a gente garimpa achados na Shopee com preço baixo de verdade.",
            fone="E as ofertas chegam direto no seu celular.",
            cta="Entra no canal Turbo Raiz no Telegram. É grátis, o link tá na bio."))


def voz(txt, tmp, nome):
    mp3 = tmp / f"{nome}.mp3"
    if not base.narrar(txt, mp3):
        return np.zeros(int(SR * 0.5), dtype=np.float32)
    wv = tmp / f"{nome}.wav"
    base._run(["ffmpeg", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(wv)])
    with wave.open(str(wv)) as wf:
        a = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    nz = np.nonzero(np.abs(a) > 0.01)[0]  # corta silêncio das pontas
    return a[max(0, nz[0] - 800): nz[-1] + 2000] if len(nz) else a


def gerar(tipo, saida):
    cfg = config(tipo)
    tmp = Path(tempfile.mkdtemp())
    vozes = {k: voz(t, tmp, k) for k, t in cfg["falas"].items()}
    dur = {k: len(a) / SR for k, a in vozes.items()}
    T = {}
    T["gancho"] = 0.0
    T["cards"] = max(2.2, dur["gancho"] + 0.5)
    seg_cards = max(3.6, dur["cards"] + 0.4)
    T["fone"] = T["cards"] + seg_cards
    T["cta"] = T["fone"] + max(3.2, dur["fone"] + 1.2)
    TOTAL = T["cta"] + max(4.0, dur["cta"] + 1.2)
    card_dur = seg_cards / len(cfg["prods"])

    cards = []
    for nome, preco, url in cfg["prods"]:
        c = Image.new("RGBA", (760, 1000), (0, 0, 0, 0))
        d = ImageDraw.Draw(c)
        d.rounded_rectangle([0, 0, 759, 999], 48, fill=(26, 26, 26, 255), outline=Y + (255,), width=5)
        foto = Image.new("RGB", (680, 600), "white")
        try:
            f2 = ImageOps.contain(imagem(url), (640, 560), Image.LANCZOS)
            foto.paste(f2, ((680 - f2.width) // 2, (600 - f2.height) // 2))
        except Exception as e:
            print(f"[aviso] foto: {e}")
        mk = Image.new("L", (680, 600), 0)
        ImageDraw.Draw(mk).rounded_rectangle([0, 0, 680, 600], 32, fill=255)
        c.paste(foto, (40, 40), mk)
        t = m.texto_img(nome, base.ANTON, 66, BR)
        c.alpha_composite(t, ((760 - t.width) // 2, 670))
        p = m.texto_img(f"R$ {preco_br(preco)}", base.ANTON, 140, Y)
        c.alpha_composite(p, ((760 - p.width) // 2, 770))
        cards.append(c)
    notifs = [(n.capitalize() if i else "BAIXOU: " + n.capitalize(), f"R$ {preco_br(pr)}")
              for i, (n, pr, _) in enumerate(cfg["prods"])]

    def notif_img(txt, preco):
        im = Image.new("RGBA", (800, 150), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 799, 149], 34, fill=(245, 245, 245, 250))
        d.ellipse([24, 30, 114, 120], fill=Y + (255,))
        s = m.texto_img("TR", base.ANTON, 46, (14, 14, 14))
        im.alpha_composite(s, (69 - s.width // 2, 75 - s.height // 2))
        im.alpha_composite(m.texto_img(CANAL_NOME, base.FB, 32, (40, 40, 40)), (140, 22))
        im.alpha_composite(m.texto_img(txt[:30], base.FM, 36, (20, 20, 20)), (140, 72))
        c = m.texto_img(preco, base.ANTON, 46, (210, 40, 40))
        im.alpha_composite(c, (790 - c.width, 18))
        return im
    notif_imgs = [notif_img(*n) for n in notifs]

    def celular(dst, cy, t):
        w, h = 860, 1300
        ph = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ph)
        d.rounded_rectangle([0, 0, w - 1, h - 1], 90, fill=(10, 10, 10, 255), outline=(70, 70, 70, 255), width=8)
        d.rounded_rectangle([24, 24, w - 25, h - 25], 70, fill=(28, 38, 52, 255))
        d.rounded_rectangle([w / 2 - 90, 44, w / 2 + 90, 82], 19, fill=(10, 10, 10, 255))
        hora = m.texto_img(cfg["hora"], base.FB, 120, BR)
        ph.alpha_composite(hora, ((w - hora.width) // 2, 140))
        for i, n in enumerate(notif_imgs):
            tl = t - 0.35 - i * 0.55
            if tl <= 0:
                continue
            e = m.ease_out_back(tl / 0.35)
            y = 360 + i * 175
            ph.alpha_composite(n.resize((max(1, int(800 * e)), max(1, int(150 * e)))),
                               (int((w - 800 * e) / 2), int(y + 75 - 75 * e)))
        m.colar_escalado(dst, ph, W / 2, cy, 1.0)

    bg = m.fundo_base()
    parts = m.Particulas(50)
    glow = m.brilho_circular(420)
    marca = m.texto_img("TURBO RAIZ ", base.ANTON, 46, BR)
    marca2 = m.texto_img("BRASIL", base.ANTON, 46, Y)
    mudo = tmp / "mudo.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r",
         str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         str(mudo)], stdin=subprocess.PIPE)
    for q in range(int(TOTAL * FPS)):
        t = q / FPS
        fr = bg.copy()
        d = ImageDraw.Draw(fr, "RGBA")
        parts.desenhar(d, t)
        if t < T["cards"]:
            m.palavras_pop(fr, cfg["gancho"][0], 720, t - 0.05, tam=140, cor=Y if cfg["story"] else BR, atraso=0.12)
            m.palavras_pop(fr, cfg["gancho"][1], 1030, t - 0.45, tam=100, cor=BR if cfg["story"] else Y, atraso=0.09)
        elif t < T["fone"]:
            k = min(int((t - T["cards"]) / card_dur), len(cards) - 1)
            tl = t - T["cards"] - k * card_dur
            m.colar_escalado(fr, glow, W / 2, 900, 1.2, 0.6)
            dx = (1 - m.ease_out_cubic(tl / 0.22)) * W * 0.9
            m.colar_escalado(fr, cards[k], W / 2 + dx, 920, 1.0, 1.0, rot=(1 - m.ease_out_cubic(tl / 0.3)) * -8)
            top = m.texto_img(cfg["topo_cards"], base.ANTON, 84, Y)
            fr.alpha_composite(top, ((W - top.width) // 2, 230))
            cont = m.texto_img(f"{k + 1}/{len(cards)}", base.FB, 46, CINZA)
            fr.alpha_composite(cont, ((W - cont.width) // 2, 1480))
        elif t < T["cta"]:
            tl = t - T["fone"]
            celular(fr, 1110 + (1 - m.ease_out_back(tl / 0.5)) * 1200, tl)
            a = m.texto_img("ACHADOS QUE CHEGAM", base.ANTON, 88, BR)
            b = m.texto_img("NO SEU CELULAR", base.ANTON, 88, Y)
            fr.alpha_composite(a, ((W - a.width) // 2, 200))
            fr.alpha_composite(b, ((W - b.width) // 2, 300))
        else:
            tl = t - T["cta"]
            if cfg["story"]:
                m.palavras_pop(fr, cfg["cta"][0], 440, tl, tam=104, cor=Y, atraso=0.08)
                m.palavras_pop(fr, cfg["cta"][1], 600, tl - 0.25, tam=88, cor=BR, atraso=0.07)
                y0 = 790
            else:
                m.palavras_pop(fr, cfg["cta"][0], 640, tl, tam=150, cor=Y, atraso=0.1)
                m.palavras_pop(fr, cfg["cta"][1], 820, tl - 0.25, tam=86, cor=BR, atraso=0.07)
                y0 = 1000
            for i, it in enumerate(cfg["itens"]):
                a = min(1, max(0, (tl - 0.6 - i * 0.18) * 4))
                m.colar_escalado(fr, m.texto_img("•  " + it, base.FB, 50, BR), W / 2, y0 + i * 78, 1, a)
            a = min(1, max(0, (tl - 1.1) * 3))
            if cfg["story"] and a > 0:
                caixa = Image.new("RGBA", (820, 300), (0, 0, 0, 0))
                dc = ImageDraw.Draw(caixa)
                for x in range(0, 820, 40):
                    dc.line([(x, 2), (x + 22, 2)], fill=Y + (255,), width=5)
                    dc.line([(x, 297), (x + 22, 297)], fill=Y + (255,), width=5)
                for yy in range(0, 300, 40):
                    dc.line([(2, yy), (2, yy + 22)], fill=Y + (255,), width=5)
                    dc.line([(817, yy), (817, yy + 22)], fill=Y + (255,), width=5)
                m.colar_escalado(fr, caixa, W / 2, 1250, 1, a)
                ya = 1050 + math.sin(tl * 7) * 10
                m.colar_escalado(fr, m.texto_img("TOQUE NO LINK", base.ANTON, 64, Y), W / 2, ya, 1, a)
                ImageDraw.Draw(fr, "RGBA").polygon([(W / 2 - 40, ya + 58), (W / 2 + 40, ya + 58), (W / 2, ya + 102)],
                                                    fill=Y + (int(255 * a),))
                m.colar_escalado(fr, m.texto_img(LINK, base.FB, 46, BR), W / 2, 1470, 1, a)
            elif not cfg["story"]:
                bot = Image.new("RGBA", (800, 140), (0, 0, 0, 0))
                ImageDraw.Draw(bot).rounded_rectangle([0, 0, 799, 139], 70, fill=Y + (255,))
                tb = m.texto_img(LINK.upper(), base.ANTON, 66, (14, 14, 14))
                bot.alpha_composite(tb, ((800 - tb.width) // 2, (140 - tb.height) // 2))
                m.colar_escalado(fr, bot, W / 2, 1360, (1 + 0.05 * math.sin(tl * 8)) * m.ease_out_back((tl - 1.2) / 0.4))
                m.colar_escalado(fr, m.texto_img("ou toque no link da bio", base.FM, 40, CINZA), W / 2, 1480, 1,
                                 min(1, max(0, (tl - 1.5) * 3)))
        fr.alpha_composite(marca, (int(W / 2 - (marca.width + marca2.width) / 2), 92))
        fr.alpha_composite(marca2, (int(W / 2 - (marca.width + marca2.width) / 2 + marca.width), 92))
        m.bandeira(ImageDraw.Draw(fr, "RGBA"), H - 68)
        rod = m.texto_img("Links de afiliado · preços sujeitos a alteração", base.FM, 28, CINZA)
        fr.alpha_composite(rod, ((W - rod.width) // 2, H - 120))
        if t > TOTAL - 0.3:
            fr.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (t - (TOTAL - 0.3)) / 0.3))))
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()

    # áudio: narração na frente, batida grave suave por baixo (sem ruído), "ding" tonal nas notificações
    n = int(TOTAL * SR)
    voz_mix = np.zeros(n, dtype=np.float32)
    for k, ini in (("gancho", 0.1), ("cards", T["cards"] + 0.1), ("fone", T["fone"] + 0.1), ("cta", T["cta"] + 0.2)):
        a = vozes[k]
        s = int(ini * SR)
        voz_mix[s:s + len(a)] += a[: max(0, n - s)]
    fundo = np.zeros(n, dtype=np.float32)
    beat = 60 / 118
    L = int(0.3 * SR)
    tt = np.arange(L) / SR
    kick = np.sin(2 * math.pi * np.cumsum(np.linspace(110, 42, L)) / SR) * np.exp(-tt * 12)
    b = 0.0
    while b < TOTAL - 0.4:
        s = int(b * SR)
        fundo[s:s + L] += kick[: max(0, n - s)]
        b += beat
    for i in range(len(notif_imgs)):
        Ld = int(0.3 * SR)
        td = np.arange(Ld) / SR
        ding = (np.sin(2 * math.pi * 1046 * td) + 0.4 * np.sin(2 * math.pi * 1568 * td)) * np.exp(-td * 10)
        s = int((T["fone"] + 0.35 + i * 0.55) * SR)
        fundo[s:s + Ld] += ding[: max(0, n - s)] * 0.5
    env = np.convolve(np.abs(voz_mix), np.ones(SR // 8) / (SR // 8), mode="same")
    mix = voz_mix / (np.max(np.abs(voz_mix)) or 1) * 0.9 + fundo / (np.max(np.abs(fundo)) or 1) * np.where(env > 0.01, 0.12, 0.28)
    fade = np.ones(n, dtype=np.float32)
    fade[-int(0.3 * SR):] = np.linspace(1, 0, int(0.3 * SR))
    mix = mix * fade / (np.max(np.abs(mix)) or 1) * 0.92
    est = np.repeat((mix * 32767).astype(np.int16)[:, None], 2, axis=1)
    aw = tmp / "a.wav"
    with wave.open(str(aw), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(est.tobytes())
    base._run(["ffmpeg", "-y", "-i", str(mudo), "-i", str(aw), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-shortest", "-movflags", "+faststart", str(saida)])
    print(f"ok {saida} ({TOTAL:.1f}s)")


if __name__ == "__main__":
    tipo = sys.argv[1] if len(sys.argv) > 1 else "carro"
    (RAIZ / "saida").mkdir(exist_ok=True)
    gerar(tipo, RAIZ / "saida" / f"promo_{tipo}.mp4")
