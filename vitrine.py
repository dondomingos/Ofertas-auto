"""Vitrine pública dos produtos (link da bio do TikTok).

Os produtos ficam em data/vitrine.json e a página é gerada em docs/index.html,
servida de graça pelo GitHub Pages. O mais novo aparece no topo.
"""

import html
import json
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).parent
DADOS = RAIZ / "data" / "vitrine.json"
PAGINA = RAIZ / "docs" / "index.html"
MAX_ITENS = 60


def carregar() -> list[dict]:
    if DADOS.exists():
        return json.loads(DADOS.read_text("utf-8"))
    return []


def adicionar(produtos: list[dict]) -> None:
    itens = carregar()
    existentes = {i["id"] for i in itens}
    numero = max([i["numero"] for i in itens], default=0)
    for p in produtos:
        if p["id"] in existentes or not p.get("link"):
            continue
        numero += 1
        itens.append({
            "id": p["id"], "numero": numero, "nome": p["nome"].strip(),
            "preco": round(float(p["preco"]), 2), "nota": float(p.get("avaliacao") or 0),
            "vendas": int(p.get("vendas") or 0), "imagem": p.get("imagem", ""),
            "link": p["link"], "adicionado": datetime.now(timezone.utc).isoformat(),
        })
    itens = sorted(itens, key=lambda i: i["numero"], reverse=True)[:MAX_ITENS]
    DADOS.parent.mkdir(exist_ok=True)
    DADOS.write_text(json.dumps(itens, ensure_ascii=False, indent=1), "utf-8")
    gerar_html(itens)


def _preco(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_html(itens: list[dict] | None = None) -> None:
    itens = itens if itens is not None else carregar()
    cards = []
    for i in itens:
        nota = f'<span class="nota">★ {str(round(i["nota"], 1)).replace(".", ",")}</span>' if i["nota"] else ""
        vendas = f'<span class="vendas">{i["vendas"]:,} vendidos</span>'.replace(",", ".") if i["vendas"] else ""
        cards.append(f"""
  <article class="card" data-busca="{html.escape((str(i['numero']) + ' ' + i['nome']).lower())}">
    <a class="foto" href="{html.escape(i['link'])}" target="_blank" rel="nofollow sponsored noopener">
      <img src="{html.escape(i['imagem'])}" alt="{html.escape(i['nome'])}" loading="lazy">
    </a>
    <div class="info">
      <div class="topo"><span class="num">Nº {i['numero']}</span>{nota}</div>
      <h2>{html.escape(i['nome'])}</h2>
      <div class="preco">R$ {_preco(i['preco'])}</div>
      {vendas}
    </div>
    <a class="botao" href="{html.escape(i['link'])}" target="_blank" rel="nofollow sponsored noopener">VER NA SHOPEE ↗</a>
  </article>""")
    atualizado = datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y")
    pagina = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Turbo Raiz Brasil — Achados Auto</title>
<meta name="description" content="Achados automotivos com desconto na Shopee: carro e moto.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Barlow:wght@500;700&display=swap" rel="stylesheet">
<style>
  :root {{ --y:#FFC400; --bg:#0e0e0e; --card:#1a1a1a; --txt:#f5f5f5; --cinza:#a8a8a8; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:var(--bg); color:var(--txt); font-family:Barlow, system-ui, sans-serif; }}
  header {{ text-align:center; padding:28px 16px 8px; }}
  .marca {{ font-family:Anton, Impact, sans-serif; font-size:34px; letter-spacing:2px; }}
  .marca b {{ color:var(--y); font-weight:400; }}
  .sub {{ color:var(--cinza); margin-top:6px; font-size:15px; }}
  .busca {{ position:sticky; top:0; background:var(--bg); padding:12px 16px; z-index:2; }}
  .busca input {{ width:100%; padding:14px 18px; border-radius:30px; border:1px solid #333;
                  background:#151515; color:var(--txt); font-size:16px; }}
  main {{ max-width:560px; margin:0 auto; padding:4px 16px 24px; display:grid; gap:16px; }}
  .contagem {{ color:var(--cinza); font-weight:700; letter-spacing:1px; font-size:14px; padding:4px 2px; }}
  .card {{ background:var(--card); border:1px solid #262626; border-radius:22px; padding:16px;
           display:grid; grid-template-columns:120px 1fr; gap:14px; }}
  .foto {{ display:block; width:120px; height:120px; overflow:hidden; border-radius:14px; background:#fff; }}
  .foto img {{ width:120px; height:120px; object-fit:contain; color:transparent; font-size:0; }}
  .topo {{ display:flex; gap:10px; align-items:center; }}
  .num {{ background:var(--y); color:#111; font-family:Anton, Impact, sans-serif; padding:2px 10px; border-radius:8px; }}
  .nota {{ color:var(--y); font-weight:700; }}
  h2 {{ font-size:16px; line-height:1.25; margin:8px 0 6px; font-weight:700;
        display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }}
  .preco {{ font-family:Anton, Impact, sans-serif; color:var(--y); font-size:28px; }}
  .vendas {{ color:var(--cinza); font-size:13px; }}
  .botao {{ grid-column:1 / -1; text-align:center; background:var(--y); color:#111; text-decoration:none;
            font-family:Anton, Impact, sans-serif; font-size:20px; letter-spacing:1px; padding:14px; border-radius:30px; }}
  footer {{ text-align:center; color:var(--cinza); font-size:13px; padding:8px 24px 0; line-height:1.5; }}
  .bandeira {{ height:28px; margin-top:20px;
     background:repeating-conic-gradient(#e6e6e6 0 25%, #0e0e0e 0 50%) 0 0/28px 28px; }}
</style>
</head>
<body>
<header>
  <div class="marca">TURBO RAIZ <b>BRASIL</b></div>
  <p class="sub">Achados automotivos com desconto · carro e moto 🚗🏍️</p>
</header>
<div class="busca"><input id="q" type="search" placeholder="Buscar pelo número ou nome — ex.: 3 ou capacete"></div>
<main>
  <div class="contagem">{len(itens)} PRODUTOS · MAIS NOVO NO TOPO</div>
  {''.join(cards)}
</main>
<footer>
  Links de afiliado Shopee: comprando por aqui você apoia a Turbo Raiz Brasil sem pagar nada a mais.
  Preço e disponibilidade podem mudar na loja — vale o que estiver lá na hora da compra.<br>
  Atualizado em {atualizado}.
</footer>
<div class="bandeira"></div>
<script>
  const q = document.getElementById('q');
  q.addEventListener('input', () => {{
    const t = q.value.trim().toLowerCase();
    document.querySelectorAll('.card').forEach(c => {{
      const n = c.querySelector('.num').textContent.replace('Nº ', '');
      c.style.display = !t || n === t || c.dataset.busca.includes(t) ? '' : 'none';
    }});
  }});
</script>
</body>
</html>
"""
    PAGINA.parent.mkdir(exist_ok=True)
    PAGINA.write_text(pagina, "utf-8")
