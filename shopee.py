"""Cliente da Shopee Affiliate Open API (Brasil)."""

import hashlib
import json
import time

import requests

ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"

QUERY_PRODUTOS = """
query ($keyword: String, $page: Int, $limit: Int, $sortType: Int) {
  productOfferV2(keyword: $keyword, page: $page, limit: $limit, sortType: $sortType) {
    nodes {
      itemId
      productName
      price
      priceMin
      priceMax
      priceDiscountRate
      commissionRate
      sales
      ratingStar
      imageUrl
      shopName
      offerLink
      productLink
    }
    pageInfo { page limit hasNextPage }
  }
}
"""


class ShopeeAPI:
    def __init__(self, app_id: str, secret: str):
        self.app_id = app_id
        self.secret = secret

    def _post(self, query: str, variables: dict, tentativas: int = 3) -> dict:
        """Chama a API com novas tentativas para erros temporários (ex.: 10000)."""
        for i in range(tentativas):
            try:
                return self._post_uma_vez(query, variables)
            except Exception:
                if i == tentativas - 1:
                    raise
                time.sleep(5 * (i + 1))

    def _post_uma_vez(self, query: str, variables: dict) -> dict:
        payload = json.dumps({"query": query, "variables": variables}, separators=(",", ":"))
        ts = str(int(time.time()))
        assinatura = hashlib.sha256(
            (self.app_id + ts + payload + self.secret).encode("utf-8")
        ).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={self.app_id}, Timestamp={ts}, Signature={assinatura}",
        }
        resp = requests.post(ENDPOINT, data=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        dados = resp.json()
        if dados.get("errors"):
            raise RuntimeError(f"Erro da API Shopee: {dados['errors']}")
        return dados["data"]

    def buscar(self, palavra: str, limite: int = 20) -> list[dict]:
        """Busca produtos por palavra-chave, ordenados por mais vendidos."""
        dados = self._post(
            QUERY_PRODUTOS,
            {"keyword": palavra, "page": 1, "limit": limite, "sortType": 2},
        )
        nos = (dados.get("productOfferV2") or {}).get("nodes") or []
        return [normalizar(n, palavra) for n in nos]


def _num(valor, padrao=0.0) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def normalizar(no: dict, palavra: str) -> dict:
    """Converte um produto da API para o formato interno."""
    preco = _num(no.get("priceMin")) or _num(no.get("price"))
    taxa = _num(no.get("commissionRate"))
    return {
        "id": f"shopee:{no.get('itemId')}",
        "loja": "Shopee",
        "nome": (no.get("productName") or "").strip(),
        "preco": preco,
        "desconto_loja": int(_num(no.get("priceDiscountRate"))),
        "comissao": taxa if taxa <= 1 else taxa / 100,
        "vendas": int(_num(no.get("sales"))),
        "avaliacao": _num(no.get("ratingStar")),
        "imagem": no.get("imageUrl") or "",
        "vendedor": no.get("shopName") or "",
        "link": no.get("offerLink") or no.get("productLink") or "",
        "palavra": palavra,
    }
