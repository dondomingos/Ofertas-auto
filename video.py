"""Gera um vídeo vertical narrado (1080x1920) a partir da foto do produto."""

import asyncio
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS = 1080, 1920, 30
FONTES = Path(__file__).parent / "fonts"
ANTON = str(FONTES / "Anton-Regular.ttf")
FB = str(FONTES / "FiraSans-Bold.ttf")
FM = str(FONTES / "FiraSans-Medium.ttf")
Y, BG, BR, CINZA = (255, 196, 0), (14, 14, 14), (245, 245, 245), (190, 190, 190)
VOZ = "pt-BR-AntonioNeural"


def f(p, s):
    return ImageFont.truetype(p, s)


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _duracao(arq: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(arq)], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


def baixar_imagem(url: str) -> Image.Image:
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")


def _quebrar(d, texto, fonte, maxw):
    linhas, atual = [], ""
    for p in texto.split():
        t = (atual + " " + p).strip()
        if d.textlength(t, font=fonte) <= maxw:
            atual = t
        else:
            if atual:
                linhas.append(atual)
            atual = p
    linhas.append(atual)
    return linhas


def _marca(d):
    ft = f(ANTON, 46)
    a, b = "TURBO RAIZ ", "BRASIL"
    wa, wb = d.textlength(a, font=ft), d.textlength(b, font=ft)
    x = (W - wa - wb) / 2
    d.text((x, 90), a, font=ft, fill=BR)
    d.text((x + wa, 90), b, font=ft, fill=Y)


def _bandeira(d, y, q=36):
    for i in range(W // q + 2):
        for r in range(2):
            if (i + r) % 2 == 0:
                d.rectangle([i * q, y + r * q, i * q + q - 1, y + r * q + q - 1], fill=(230, 230, 230))


def quadro(foto: Image.Image, cena: dict, i: int, total: int, nota: str) -> Image.Image:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    _marca(d)
    _bandeira(d, H - 72)
    # barra de progresso das cenas
    larg = (W - 160 - (total - 1) * 12) / total
    for k in range(total):
        x0 = 80 + k * (larg + 12)
        d.rounded_rectangle([x0, 180, x0 + larg, 190], 5, fill=Y if k <= i else (60, 60, 60))

    # cartão branco com a foto
    lado = 860
    cx, cy = (W - lado) // 2, 260
    cartao = Image.new("RGB", (lado, lado), "white")
    f2 = ImageOps.contain(foto, (lado - 40, lado - 40), Image.LANCZOS)
    if f2.width < 500:
        f2 = f2.filter(ImageFilter.UnsharpMask(2, 80, 2))
    cartao.paste(f2, ((lado - f2.width) // 2, (lado - f2.height) // 2))
    m = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, lado, lado], 44, fill=255)
    im.paste(cartao, (cx, cy), m)

    tela = cena["tela"].upper()
    y = cy + lado + 70
    eh_preco = tela.startswith("R$")
    if eh_preco:
        d.text((W // 2, y + 90), tela, font=f(ANTON, 190), fill=Y, anchor="mm")
        d.text((W // 2, y + 230), f"★ {nota} na Shopee", font=f(FB, 46), fill=BR, anchor="mm")
    else:
        tam = 120 if len(tela) <= 18 else 96
        ft = f(ANTON, tam)
        for ln in _quebrar(d, tela, ft, W - 140)[:3]:
            d.text((W // 2, y), ln, font=ft, fill=Y if i == 0 or i == total - 1 else BR, anchor="mt")
            y += int(tam * 1.15)
        # legenda da fala
        fl = f(FM, 44)
        y += 30
        for ln in _quebrar(d, cena["fala"], fl, W - 160)[:3]:
            d.text((W // 2, y), ln, font=fl, fill=CINZA, anchor="mt")
            y += 58
    d.text((W // 2, H - 120), "Link de afiliado · preço sujeito a alteração",
           font=f(FM, 32), fill=CINZA, anchor="mm")
    return im


async def _tts(texto: str, saida: Path):
    import edge_tts
    await edge_tts.Communicate(texto, VOZ, rate="+8%").save(str(saida))


PIPER_MODELO = Path(__file__).parent / "vozes" / "pt_BR-faber-medium.onnx"
_edge_ok = True


def _piper(texto: str, saida: Path) -> bool:
    if not PIPER_MODELO.exists():
        return False
    wav = saida.with_suffix(".piper.wav")
    subprocess.run(["piper", "-m", str(PIPER_MODELO), "-f", str(wav)], input=texto,
                   text=True, check=True, capture_output=True)
    # o Piper fala devagar: acelera um pouco para ritmo de anúncio
    _run(["ffmpeg", "-y", "-i", str(wav), "-af", "atempo=1.15", str(saida)])
    return saida.exists() and saida.stat().st_size > 1000


def narrar(texto: str, saida: Path) -> bool:
    """Tenta a voz neural do edge-tts; se falhar, usa o Piper (offline)."""
    global _edge_ok
    if _edge_ok:
        try:
            asyncio.run(_tts(texto, saida))
            if saida.exists() and saida.stat().st_size > 1000:
                return True
        except Exception as e:
            print(f"[aviso] edge-tts indisponível ({str(e)[:80]}); usando Piper.")
        _edge_ok = False
    try:
        return _piper(texto, saida)
    except Exception as e:
        print(f"[aviso] Piper falhou ({str(e)[:120]}); vídeo sai sem voz.")
        return False


def gerar_video(p: dict, roteiro: dict, saida: Path) -> Path:
    foto = baixar_imagem(p["imagem"]) if p.get("imagem") else Image.new("RGB", (800, 800), "white")
    cenas = roteiro["cenas"]
    tmp = Path(tempfile.mkdtemp())
    partes_v, partes_a = [], []
    com_voz = True
    for i, c in enumerate(cenas):
        png = tmp / f"c{i}.png"
        quadro(foto, c, i, len(cenas), f"{p['avaliacao']:.1f}".replace(".", ",")).save(png)
        mp3 = tmp / f"c{i}.mp3"
        tem = com_voz and narrar(c["fala"], mp3)
        com_voz = com_voz and tem
        dur = max(2.2, (_duracao(mp3) + 0.35) if tem else 0.42 * len(c["fala"].split()) + 0.8)
        n = int(dur * FPS)
        wav = tmp / f"c{i}.wav"
        if tem:
            _run(["ffmpeg", "-y", "-i", str(mp3), "-af", f"apad,atrim=0:{n / FPS}",
                  "-ar", "44100", "-ac", "2", str(wav)])
        else:
            _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                  "-t", str(n / FPS), str(wav)])
        partes_a.append(wav)
        mp4 = tmp / f"c{i}.mp4"
        zoom = f"zoompan=z='1+0.04*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}"
        _run(["ffmpeg", "-y", "-i", str(png), "-vf",
              f"scale=2160:-1,{zoom},fade=t=in:st=0:d=0.15,format=yuv420p",
              "-frames:v", str(n), "-c:v", "libx264", "-crf", "21", "-preset", "veryfast", str(mp4)])
        partes_v.append(mp4)

    lista_v = tmp / "v.txt"
    lista_v.write_text("".join(f"file '{x}'\n" for x in partes_v))
    lista_a = tmp / "a.txt"
    lista_a.write_text("".join(f"file '{x}'\n" for x in partes_a))
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista_v),
          "-f", "concat", "-safe", "0", "-i", str(lista_a),
          "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
          "-shortest", "-movflags", "+faststart", str(saida)])
    shutil.rmtree(tmp, ignore_errors=True)
    return saida
