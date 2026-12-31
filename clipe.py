"""Monta o post final a partir de um clipe de IA (Google Flow/Veo) enviado
pelo Telegram: gancho animado, legenda palavra por palavra, carimbo de preço
e cartão final com chamada. Vertical 1080x1920, 30 fps, até ~12 s.
"""

import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import motion as m
import video as base

W, H, FPS, SR = m.W, m.H, m.FPS, m.SR
Y, BR = m.Y, m.BR
FIM = 2.6  # duração do cartão final (s)


def _duracao(arq: Path) -> float:
    return base._duracao(arq)


def _tem_audio(arq: Path) -> bool:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                          "stream=index", "-of", "csv=p=0", str(arq)], capture_output=True, text=True).stdout
    return bool(out.strip())


def _ler_wav_mono(arq: Path, n: int) -> np.ndarray:
    with wave.open(str(arq)) as wf:
        a = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return np.pad(a, (0, max(0, n - len(a))))[:n]


def montar(clipe: Path, p: dict, roteiro: dict, saida: Path) -> Path:
    tmp = Path(tempfile.mkdtemp())
    dur_clipe = min(9.5, max(3.0, _duracao(clipe)))
    total = dur_clipe + FIM
    cenas = roteiro["cenas"]
    gancho = cenas[0]
    preco_txt = f"R$ {f'{p['preco']:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')}"
    nota = float(p.get("avaliacao") or 0)

    # ---- narração: gancho sobre o clipe, preço + chamada no cartão final
    falas = [(0.15, gancho["fala"]), (dur_clipe + 0.1, f"Sai por {preco_txt.replace('R$ ', '')} reais. Link na bio!")]
    vozes = []
    for i, (t0, txt) in enumerate(falas):
        mp3 = tmp / f"f{i}.mp3"
        if base.narrar(txt, mp3):
            wv = tmp / f"f{i}.wav"
            base._run(["ffmpeg", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(wv)])
            vozes.append((t0, _ler_wav_mono(wv, int(SR * 6))))
    dur_gancho = max(2.4, min(dur_clipe - 0.5, (len(vozes[0][1][np.abs(vozes[0][1]) > 0.01]) / SR + 0.6) if vozes else 3.0))

    # ---- frames do clipe (cortado para 9:16)
    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(clipe), "-t", str(dur_clipe), "-vf",
         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    mudo = tmp / "mudo.mp4"
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(mudo)], stdin=subprocess.PIPE)

    marca = m.texto_img("TURBO RAIZ ", base.ANTON, 44, BR, contorno=3)
    marca2 = m.texto_img("BRASIL", base.ANTON, 44, Y, contorno=3)
    sombra_topo = Image.new("RGBA", (W, 420), (0, 0, 0, 0))
    dsh = ImageDraw.Draw(sombra_topo)
    for yy in range(420):
        dsh.line([(0, yy), (W, yy)], fill=(0, 0, 0, int(150 * (1 - yy / 420))))
    sombra_base = sombra_topo.transpose(Image.FLIP_TOP_BOTTOM)
    ultimo = None
    q = 0
    tam_quadro = W * H * 3
    while True:
        buf = dec.stdout.read(tam_quadro)
        if len(buf) < tam_quadro:
            break
        t = q / FPS
        fr = Image.frombuffer("RGB", (W, H), buf).convert("RGBA")
        fr.alpha_composite(sombra_topo, (0, 0))
        fr.alpha_composite(sombra_base, (0, H - 420))
        fr.alpha_composite(marca, (int(W / 2 - (marca.width + marca2.width) / 2), 70))
        fr.alpha_composite(marca2, (int(W / 2 - (marca.width + marca2.width) / 2 + marca.width), 70))
        if t < dur_gancho + 0.3:  # gancho grande no terço superior
            a = 1 - max(0, (t - dur_gancho) / 0.3)
            camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            m.palavras_pop(camada, gancho["tela"].upper(), 330, t, tam=118, cor=Y)
            if a < 1:
                camada.putalpha(camada.getchannel("A").point(lambda v: int(v * a)))
            fr.alpha_composite(camada)
            m.legenda(fr, gancho["fala"], t, dur_gancho)
        elif t > dur_gancho + 0.3:  # selo de preço entra antes do fim do clipe
            tl = t - dur_gancho - 0.3
            selo = Image.new("RGBA", (620, 170), (0, 0, 0, 0))
            ImageDraw.Draw(selo).rounded_rectangle([0, 0, 619, 169], 40, fill=(14, 14, 14, 230), outline=Y + (255,), width=5)
            tp = m.texto_img(preco_txt, base.ANTON, 110, Y)
            selo.alpha_composite(tp, ((620 - tp.width) // 2, (170 - tp.height) // 2))
            m.colar_escalado(fr, selo, W / 2, H - 420, m.ease_out_back(tl / 0.4), min(1, tl * 4), rot=-3)
        enc.stdin.write(fr.convert("RGB").tobytes())
        ultimo = fr
        q += 1
    dec.wait()
    dur_clipe = q / FPS
    total = dur_clipe + FIM

    # ---- cartão final: último quadro desfocado + produto + preço + chamada
    from PIL import ImageFilter
    fundo = ultimo.convert("RGB").filter(ImageFilter.GaussianBlur(18)).convert("RGBA") if ultimo else m.fundo_base()
    fundo.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 150)))
    prod = None
    if p.get("imagem"):
        try:
            prod, _, _ = m.preparar_produto(base.baixar_imagem(p["imagem"]), alvo=560)
        except Exception:
            prod = None
    glow = m.brilho_circular(330)
    for k in range(int(FIM * FPS)):
        tl = k / FPS
        fr = fundo.copy()
        if prod is not None:
            m.colar_escalado(fr, glow, W / 2, 640, 1.0, 0.7)
            m.colar_escalado(fr, prod, W / 2, 640 + math.sin(tl * 2.4) * 12, m.ease_out_back(tl / 0.45))
        pr = m.texto_img(preco_txt, base.ANTON, 190, Y, contorno=6)
        e = (tl - 0.15) / 0.3
        m.colar_escalado(fr, pr, W / 2, 1110, (1 + 0.8 * (1 - m.ease_out_back(e))) if e > 0 else 0, min(1, max(0, e * 3)), rot=-4)
        if nota:
            vend = int(p.get('vendas') or 0)
            txt = str(round(nota, 1)).replace('.', ',') + (f"  ·  {vend:,} vendidos".replace(",", ".") if vend else "")
            info = m.texto_img(txt, base.FB, 48, BR)
            a = min(1, max(0, (tl - 0.5) * 3))
            m.colar_escalado(fr, info, W / 2 + 28, 1270, 1, a)
            m.colar_escalado(fr, m.estrela_img(Y, 22), W / 2 + 28 - info.width / 2 - 30, 1267, 1, a)
        bot = Image.new("RGBA", (720, 130), (0, 0, 0, 0))
        ImageDraw.Draw(bot).rounded_rectangle([0, 0, 719, 129], 65, fill=Y + (255,))
        tb = m.texto_img("TOQUE NO LINK DA BIO", base.ANTON, 60, (14, 14, 14))
        bot.alpha_composite(tb, ((720 - tb.width) // 2, (130 - tb.height) // 2))
        m.colar_escalado(fr, bot, W / 2, 1460, (1 + 0.05 * math.sin(tl * 8)) * m.ease_out_back((tl - 0.6) / 0.35))
        rod = m.texto_img("Vídeo ilustrativo feito com IA · link de afiliado", base.FM, 30, (190, 190, 190))
        fr.alpha_composite(rod, ((W - rod.width) // 2, H - 110))
        if tl < 0.12:  # flash de transição
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(200 * (1 - tl / 0.12)))))
        enc.stdin.write(fr.convert("RGB").tobytes())
    enc.stdin.close()
    enc.wait()

    # ---- áudio: som do clipe (baixo) + narração + "pop" no preço
    n = int(total * SR)
    mix = np.zeros(n, dtype=np.float32)
    if _tem_audio(clipe):
        cw = tmp / "clip.wav"
        base._run(["ffmpeg", "-y", "-i", str(clipe), "-t", str(dur_clipe), "-ar", str(SR), "-ac", "1", str(cw)])
        mix += _ler_wav_mono(cw, n) * 0.35
    for t0, a in vozes:
        s = int(t0 * SR)
        mix[s:s + len(a)] += a[: max(0, n - s)]
    L = int(0.18 * SR)
    tt = np.arange(L) / SR
    pop = np.sin(2 * math.pi * np.cumsum(np.linspace(900, 180, L)) / SR) * np.exp(-tt * 22) * 0.45
    s3 = int((dur_clipe + 0.15) * SR)
    mix[s3:s3 + L] += pop[: max(0, n - s3)]
    mix = mix / (np.max(np.abs(mix)) or 1) * 0.92
    est = np.repeat((mix * 32767).astype(np.int16)[:, None], 2, axis=1)
    aw = tmp / "audio.wav"
    with wave.open(str(aw), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(est.tobytes())
    base._run(["ffmpeg", "-y", "-i", str(mudo), "-i", str(aw), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-shortest", "-movflags", "+faststart", str(saida)])
    return saida
