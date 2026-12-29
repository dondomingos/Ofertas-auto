"""Vídeo de produto com motion design (1080x1920, 30 fps), quadro a quadro.

Cenas: gancho -> benefícios (com avaliação) -> preço (carimbo) -> chamada.
Produto recortado do fundo branco, flutuando com brilho e sombra; textos
entram palavra por palavra; legendas no estilo TikTok; transições com
"whoosh"; música de fundo opcional (arquivos em musicas/).
"""

import math
import random
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import video as base  # reaproveita narração, download e fontes

W, H, FPS, SR = 1080, 1920, 30, 44100
Y = (255, 196, 0)
BR = (248, 248, 248)
CINZA = (175, 175, 175)
RAIZ = Path(__file__).parent


# ---------------------------------------------------------------- utilidades
def ease_out_back(x, s=1.70158):
    x = min(max(x, 0.0), 1.0) - 1
    return x * x * ((s + 1) * x + s) + 1


def ease_out_cubic(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = min(max(x, 0.0), 1.0)
    return 3 * x * x - 2 * x * x * x


def fonte(caminho, tam, _cache={}):
    k = (caminho, tam)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(caminho, tam)
    return _cache[k]


def texto_img(txt, caminho, tam, cor, contorno=0, _cache={}):
    k = (txt, caminho, tam, cor, contorno)
    if k not in _cache:
        ft = fonte(caminho, tam)
        asc, desc = ft.getmetrics()
        larg = int(ft.getlength(txt)) + 2 * contorno + 8
        im = Image.new("RGBA", (larg, asc + desc + 2 * contorno + 8), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((4 + contorno, 4 + contorno), txt, font=ft, fill=cor,
                                stroke_width=contorno, stroke_fill=(0, 0, 0, 255))
        _cache[k] = im
    return _cache[k]


def colar_escalado(dst, img, cx, cy, escala, alpha=1.0, rot=0.0):
    if escala <= 0.01 or alpha <= 0.01:
        return
    w, h = max(1, int(img.width * escala)), max(1, int(img.height * escala))
    im = img.resize((w, h), Image.BILINEAR)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    if alpha < 1:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im.putalpha(a)
    dst.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def quebrar(txt, caminho, tam, maxw):
    ft = fonte(caminho, tam)
    linhas, atual = [], ""
    for p in txt.split():
        t = (atual + " " + p).strip()
        if ft.getlength(t) <= maxw:
            atual = t
        else:
            if atual:
                linhas.append(atual)
            atual = p
    linhas.append(atual)
    return linhas


# ------------------------------------------------------------ produto/recorte
def recortar(foto: Image.Image):
    """Remove o fundo branco por preenchimento a partir das bordas.

    Retorna (imagem RGBA, recortou?). Se o fundo não for branco, devolve a
    foto num cartão arredondado.
    """
    foto = foto.convert("RGB")
    foto.thumbnail((900, 900), Image.LANCZOS)
    w, h = foto.size
    marca = (1, 2, 3)
    tmp = foto.copy()
    pontos = [(x, 0) for x in range(0, w, 40)] + [(x, h - 1) for x in range(0, w, 40)] + \
             [(0, y) for y in range(0, h, 40)] + [(w - 1, y) for y in range(0, h, 40)]
    for pt in pontos:
        r, g, b = tmp.getpixel(pt)
        if min(r, g, b) > 228 and (max(r, g, b) - min(r, g, b)) < 22:
            ImageDraw.floodfill(tmp, pt, marca, thresh=26)
    arr = np.asarray(tmp)
    fundo = np.all(arr == marca, axis=2)
    if fundo.mean() < 0.12:
        lado = max(w, h) + 60
        cartao = Image.new("RGBA", (lado, lado), (255, 255, 255, 255))
        cartao.paste(foto, ((lado - w) // 2, (lado - h) // 2))
        m = Image.new("L", (lado, lado), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, lado, lado], 48, fill=255)
        cartao.putalpha(m)
        return cartao, False
    alpha = Image.fromarray(np.where(fundo, 0, 255).astype(np.uint8))
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    out = foto.convert("RGBA")
    out.putalpha(alpha)
    bbox = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
    if bbox:
        out = out.crop(bbox)
    return out, True


def preparar_produto(foto, alvo=760):
    prod, recortado = recortar(foto)
    esc = alvo / max(prod.width, prod.height)
    prod = prod.resize((int(prod.width * esc), int(prod.height * esc)), Image.LANCZOS)
    # sombra
    sombra = Image.new("RGBA", (int(prod.width * 0.9), 90), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).ellipse([0, 0, sombra.width, sombra.height], fill=(0, 0, 0, 170))
    sombra = sombra.filter(ImageFilter.GaussianBlur(22))
    return prod, sombra, recortado


# ------------------------------------------------------------------- fundo
def fundo_base():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.42) / H) ** 2)
    v = np.clip(1 - d * 1.7, 0, 1)
    r = 12 + 30 * v
    g = 12 + 26 * v
    b = 14 + 10 * v
    img = np.stack([r, g, b], axis=2).astype(np.uint8)
    return Image.fromarray(img).convert("RGBA")


def brilho_circular(raio=430):
    im = Image.new("RGBA", (raio * 2, raio * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([raio * 0.35, raio * 0.35, raio * 1.65, raio * 1.65], fill=Y + (150,))
    return im.filter(ImageFilter.GaussianBlur(raio * 0.28))


def raios(n=16, raio=900):
    im = Image.new("RGBA", (raio * 2, raio * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n * 0.55
        d.polygon([(raio, raio), (raio + raio * math.cos(a0), raio + raio * math.sin(a0)),
                   (raio + raio * math.cos(a1), raio + raio * math.sin(a1))], fill=Y + (38,))
    return im.filter(ImageFilter.GaussianBlur(3))


class Particulas:
    def __init__(self, n=40, seed=7):
        rnd = random.Random(seed)
        self.p = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(2, 6), rnd.uniform(20, 70))
                  for _ in range(n)]

    def desenhar(self, d, t):
        for x, y, r, vel in self.p:
            yy = (y - t * vel) % H
            a = int(70 + 60 * math.sin(t * 2 + x))
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=Y + (max(0, a),))


def bandeira(d, y, q=34):
    for i in range(W // q + 2):
        for r in range(2):
            if (i + r) % 2 == 0:
                d.rectangle([i * q, y + r * q, i * q + q - 1, y + r * q + q - 1], fill=(228, 228, 228, 255))


# ------------------------------------------------------------------- cenas
def palavras_pop(dst, txt, cy, t, tam=128, cor=Y, maxw=W - 120, atraso=0.07, caminho=None):
    caminho = caminho or base.ANTON
    linhas = quebrar(txt, caminho, tam, maxw)
    k = 0
    alt = int(tam * 1.12)
    y0 = cy - (len(linhas) - 1) * alt / 2
    for li, ln in enumerate(linhas):
        ws = ln.split()
        imgs = [texto_img(w, caminho, tam, cor) for w in ws]
        esp = int(tam * 0.22)
        total = sum(i.width for i in imgs) + esp * (len(imgs) - 1)
        x = W / 2 - total / 2
        for im in imgs:
            prog = (t - k * atraso) / 0.35
            esc = ease_out_back(prog) if prog > 0 else 0
            colar_escalado(dst, im, x + im.width / 2, y0 + li * alt, esc, min(1, max(0, prog * 2)))
            x += im.width + esp
            k += 1


def legenda(dst, fala, t, dur):
    """Legenda estilo TikTok: palavras acendem conforme a narração avança."""
    ws = fala.split()
    if not ws:
        return
    caminho, tam = base.FB, 50
    linhas = quebrar(fala, caminho, tam, W - 140)[:2]
    ativo = int(min(len(ws) - 1, max(0, (t / max(dur - 0.3, 0.5)) * len(ws))))
    y = H - 330
    k = 0
    for ln in linhas:
        lws = ln.split()
        imgs = []
        for w in lws:
            cor = Y if k == ativo else BR
            imgs.append(texto_img(w, caminho, tam, cor, contorno=4))
            k += 1
        esp = 14
        total = sum(i.width for i in imgs) + esp * (len(imgs) - 1)
        x = W / 2 - total / 2
        for im in imgs:
            dst.alpha_composite(im, (int(x), int(y)))
            x += im.width + esp
        y += 66


def estrela_img(cor, r=34, _cache={}):
    if (cor, r) not in _cache:
        im = Image.new("RGBA", (r * 2 + 4, r * 2 + 4), (0, 0, 0, 0))
        pts = []
        for k in range(10):
            ang = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((r + 2 + rr * math.cos(ang), r + 2 + rr * math.sin(ang)))
        ImageDraw.Draw(im).polygon(pts, fill=cor + (255,))
        _cache[(cor, r)] = im
    return _cache[(cor, r)]


def estrelas(dst, cx, cy, nota, t):
    ft_cheia = estrela_img(Y)
    ft_vazia = estrela_img((70, 70, 70))
    for i in range(5):
        x = cx + (i - 2) * 82
        colar_escalado(dst, ft_vazia, x, cy, 1)
        prog = (t - 0.25 - i * 0.09) / 0.3
        if prog > 0 and i < round(nota):
            colar_escalado(dst, ft_cheia, x, cy, ease_out_back(prog))


def gerar_video(p: dict, roteiro: dict, saida: Path, musica: Path | None = None) -> Path:
    tmp = Path(tempfile.mkdtemp())
    foto = base.baixar_imagem(p["imagem"]) if p.get("imagem") else Image.new("RGB", (800, 800), "white")
    prod, sombra, _ = preparar_produto(foto)
    cenas = roteiro["cenas"]

    # ---- narração e linha do tempo
    vozes, duracoes = [], []
    for i, c in enumerate(cenas):
        mp3 = tmp / f"v{i}.mp3"
        tem = base.narrar(c["fala"], mp3)
        if tem:
            wav = tmp / f"v{i}.wav"
            base._run(["ffmpeg", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(wav)])
            a = np.frombuffer(open(wav, "rb").read()[44:], dtype=np.int16).astype(np.float32) / 32768
        else:
            a = np.zeros(int(SR * (0.42 * len(c["fala"].split()) + 0.6)), dtype=np.float32)
        vozes.append(a)
        duracoes.append(max(2.3 if i else 2.6, len(a) / SR + 0.35))
    inicios = np.cumsum([0] + duracoes[:-1])
    total = float(sum(duracoes)) + 0.4

    tipos = []
    for i, c in enumerate(cenas):
        tela = c["tela"].upper()
        if i == 0:
            tipos.append("gancho")
        elif i == len(cenas) - 1:
            tipos.append("cta")
        elif tela.startswith("R$"):
            tipos.append("preco")
        else:
            tipos.append("beneficio")

    # ---- elementos fixos
    bg = fundo_base()
    glow = brilho_circular()
    ray = raios()
    parts = Particulas()
    marca = texto_img("TURBO RAIZ ", base.ANTON, 46, BR)
    marca2 = texto_img("BRASIL", base.ANTON, 46, Y)
    nota = float(p.get("avaliacao") or 0)
    desc = int(p.get("desconto_loja") or 0)
    selo_desc = None
    if desc >= 10:
        selo_desc = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
        dd = ImageDraw.Draw(selo_desc)
        dd.ellipse([0, 0, 259, 259], fill=(225, 30, 40, 255))
        t1 = texto_img(f"-{desc}%", base.ANTON, 96, BR)
        t2 = texto_img("OFF", base.ANTON, 52, BR)
        selo_desc.alpha_composite(t1, ((260 - t1.width) // 2, 50))
        selo_desc.alpha_composite(t2, ((260 - t2.width) // 2, 150))

    # ---- render quadro a quadro, enviado direto ao ffmpeg
    wav_final = tmp / "audio.wav"
    mp4_mudo = tmp / "mudo.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-pix_fmt", "yuv420p", str(mp4_mudo)],
        stdin=subprocess.PIPE)
    n_quadros = int(total * FPS)
    for q in range(n_quadros):
        t = q / FPS
        ci = int(np.searchsorted(inicios, t, side="right") - 1)
        ci = min(max(ci, 0), len(cenas) - 1)
        tl = t - inicios[ci]
        dur = duracoes[ci]
        tipo = tipos[ci]
        c = cenas[ci]
        fr = bg.copy()
        d = ImageDraw.Draw(fr, "RGBA")
        parts.desenhar(d, t)

        # deslocamento da transição (entra deslizando da direita)
        tr = 1 - ease_out_cubic(tl / 0.28) if ci > 0 else 0
        dx = int(tr * W * 0.35)

        # produto: posição e escala por tipo de cena
        flut = math.sin(t * 2.2) * 14
        rot = math.sin(t * 1.3) * 3
        if tipo == "gancho":
            ent = ease_out_back(tl / 0.6)
            px, py, esc = W / 2, 770 + (1 - ent) * 900, 0.92
        elif tipo == "beneficio":
            px, py, esc = W / 2 + dx, 700, 0.8
        elif tipo == "preco":
            px, py, esc = W / 2 + dx, 640, 0.66
        else:
            px, py, esc = W / 2 + dx, 690, 0.72
        pulso = 0.85 + 0.15 * math.sin(t * 3)
        if tipo == "preco":
            colar_escalado(fr, ray, px, py, 1.0, 0.9, rot=t * 25)
        colar_escalado(fr, glow, px, py + flut, esc * 1.15 * pulso, 0.75)
        colar_escalado(fr, sombra, px, py + prod.height * esc / 2 + 50, esc * (1 - flut / 300), 0.8)
        colar_escalado(fr, prod, px, py + flut, esc, 1.0, rot=rot)

        # textos por tipo
        if tipo == "gancho":
            palavras_pop(fr, c["tela"].upper(), 1330, tl - 0.25, tam=124)
        elif tipo == "beneficio":
            ent = ease_out_cubic((tl - 0.15) / 0.35)
            cx = W / 2 + (1 - ent) * 500 + dx
            linhas = quebrar(c["tela"].upper(), base.ANTON, 104, W - 220)[:2]
            alt = 120 * len(linhas) + 50
            caixa = Image.new("RGBA", (W - 120, alt), (0, 0, 0, 0))
            ImageDraw.Draw(caixa).rounded_rectangle([0, 0, W - 121, alt - 1], 34, fill=(22, 22, 22, 235),
                                                     outline=Y + (255,), width=4)
            for li, ln in enumerate(linhas):
                ti = texto_img(ln, base.ANTON, 104, BR)
                caixa.alpha_composite(ti, ((caixa.width - ti.width) // 2, 25 + li * 120))
            colar_escalado(fr, caixa, cx, 1250 + alt / 2 - 60, 1.0, ent)
            if ci == 1 and nota:
                estrelas(fr, W / 2 + dx, 1180 - 130, nota, tl)
        elif tipo == "preco":
            ent = (tl - 0.2) / 0.32
            esc_p = 1.0 + 0.9 * (1 - ease_out_back(ent)) if ent > 0 else 0
            treme = math.sin(tl * 60) * 10 * max(0, 1 - (tl - 0.2) / 0.4) if ent > 0 else 0
            pr = texto_img(c["tela"].upper(), base.ANTON, 210, Y, contorno=6)
            colar_escalado(fr, pr, W / 2 + treme + dx, 1270, esc_p, min(1, max(0, ent * 3)), rot=-4)
            if selo_desc is not None:
                colar_escalado(fr, selo_desc, W - 210 + dx, 420, ease_out_back((tl - 0.45) / 0.35), 1, rot=12)
            if nota:
                vend = f"{p.get('vendas', 0):,}".replace(",", ".")
                info = texto_img(f"{str(round(nota, 1)).replace('.', ',')}  ·  {vend} vendidos", base.FB, 50, BR)
                a_info = min(1, max(0, (tl - 0.6) * 3))
                colar_escalado(fr, info, W / 2 + dx + 30, 1450, 1, a_info)
                colar_escalado(fr, estrela_img(Y, 24), W / 2 + dx + 30 - info.width / 2 - 30, 1447, 1, a_info)
        else:  # cta
            palavras_pop(fr, c["tela"].upper(), 1250, tl - 0.15, tam=140)
            pul = 1 + 0.06 * math.sin(tl * 7)
            bot = Image.new("RGBA", (700, 130), (0, 0, 0, 0))
            ImageDraw.Draw(bot).rounded_rectangle([0, 0, 699, 129], 65, fill=Y + (255,))
            tb = texto_img("TOQUE NO LINK DA BIO", base.ANTON, 60, (14, 14, 14))
            bot.alpha_composite(tb, ((700 - tb.width) // 2, (130 - tb.height) // 2))
            colar_escalado(fr, bot, W / 2, 1450, pul * ease_out_back((tl - 0.5) / 0.4))
            seta = texto_img("↑", base.FB, 90, Y)
            colar_escalado(fr, seta, W / 2, 1600 + math.sin(tl * 8) * 14,
                           ease_out_back((tl - 0.7) / 0.3))

        # legenda da narração (exceto no preço, que já é falado na tela)
        if tipo in ("gancho", "beneficio"):
            legenda(fr, c["fala"], tl, dur)

        # topo: marca + barra de progresso
        fr.alpha_composite(marca, (int(W / 2 - (marca.width + marca2.width) / 2), 92))
        fr.alpha_composite(marca2, (int(W / 2 - (marca.width + marca2.width) / 2 + marca.width), 92))
        d = ImageDraw.Draw(fr, "RGBA")
        d.rounded_rectangle([80, 175, W - 80, 185], 5, fill=(60, 60, 60, 255))
        d.rounded_rectangle([80, 175, 80 + (W - 160) * min(1, t / total), 185], 5, fill=Y + (255,))
        bandeira(d, H - 68)
        rod = texto_img("Link de afiliado · preço sujeito a alteração", base.FM, 30, CINZA)
        fr.alpha_composite(rod, ((W - rod.width) // 2, H - 125))

        # fade de saída
        if t > total - 0.35:
            preto = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (t - (total - 0.35)) / 0.35)))
            fr.alpha_composite(preto)
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()

    # ---- áudio: voz + whoosh nas transições + "pop" no preço + música opcional
    n = int(total * SR)
    mix = np.zeros(n, dtype=np.float32)
    rnd = np.random.default_rng(3)
    for i, a in enumerate(vozes):
        s = int((inicios[i] + 0.12) * SR)
        mix[s:s + len(a)] += a[: max(0, n - s)] * 1.0
        if i > 0:  # whoosh
            L = int(0.35 * SR)
            ruido = rnd.standard_normal(L).astype(np.float32)
            ruido = np.convolve(ruido, np.ones(24) / 24, mode="same")
            env = np.sin(np.linspace(0, math.pi, L)) ** 2
            s2 = max(0, int(inicios[i] * SR) - L // 2)
            mix[s2:s2 + L] += (ruido * env * 0.5)[: max(0, n - s2)]
        if tipos[i] == "preco":
            L = int(0.18 * SR)
            tt = np.arange(L) / SR
            freq = np.linspace(900, 180, L)
            pop = np.sin(2 * math.pi * np.cumsum(freq) / SR) * np.exp(-tt * 22) * 0.45
            s3 = int((inicios[i] + 0.2) * SR)
            mix[s3:s3 + L] += pop[: max(0, n - s3)]
    if musica is None:
        lista = sorted((RAIZ / "musicas").glob("*.mp3")) if (RAIZ / "musicas").exists() else []
        musica = random.choice(lista) if lista else None
    if musica:
        mw = tmp / "m.wav"
        base._run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(musica), "-t", str(total),
                   "-ar", str(SR), "-ac", "1", str(mw)])
        m = np.frombuffer(open(mw, "rb").read()[44:], dtype=np.int16).astype(np.float32) / 32768
        m = np.pad(m, (0, max(0, n - len(m))))[:n]
        voz_env = np.convolve(np.abs(mix), np.ones(SR // 10) / (SR // 10), mode="same")
        ganho = np.where(voz_env > 0.02, 0.07, 0.16)
        mix += m * ganho
    pico = np.max(np.abs(mix)) or 1
    mix = mix / pico * 0.92
    estereo = np.repeat((mix * 32767).astype(np.int16)[:, None], 2, axis=1)
    import wave
    with wave.open(str(wav_final), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(estereo.tobytes())
    base._run(["ffmpeg", "-y", "-i", str(mp4_mudo), "-i", str(wav_final), "-c:v", "copy",
               "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(saida)])
    return saida
