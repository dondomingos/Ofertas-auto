"""Banco SQLite com histórico de preços e posts já feitos."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAMINHO = Path(__file__).parent / "data" / "ofertas.db"


def agora() -> datetime:
    return datetime.now(timezone.utc)


def conectar(caminho: str | Path = CAMINHO) -> sqlite3.Connection:
    if caminho != ":memory:":
        Path(caminho).parent.mkdir(exist_ok=True)
    con = sqlite3.connect(caminho)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS precos (
            produto_id TEXT NOT NULL,
            preco REAL NOT NULL,
            coletado_em TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_precos ON precos (produto_id, coletado_em);
        CREATE TABLE IF NOT EXISTS produtos (
            produto_id TEXT PRIMARY KEY,
            link TEXT,
            dados TEXT NOT NULL,
            salvo_em TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_produtos_link ON produtos (link);
        CREATE TABLE IF NOT EXISTS aprovados (
            produto_id TEXT PRIMARY KEY,
            aprovado_em TEXT NOT NULL,
            video_em TEXT
        );
        CREATE TABLE IF NOT EXISTS estado (
            chave TEXT PRIMARY KEY,
            valor TEXT
        );
        CREATE TABLE IF NOT EXISTS posts (
            produto_id TEXT NOT NULL,
            preco REAL NOT NULL,
            destino TEXT NOT NULL,
            postado_em TEXT NOT NULL
        );
        """
    )
    return con


def menor_preco_anterior(con, produto_id: str, dias: int) -> float | None:
    """Menor preço registrado antes desta execução, nos últimos `dias`."""
    desde = (agora() - timedelta(days=dias)).isoformat()
    linha = con.execute(
        "SELECT MIN(preco) FROM precos WHERE produto_id = ? AND coletado_em >= ?",
        (produto_id, desde),
    ).fetchone()
    return linha[0] if linha and linha[0] is not None else None


def registrar_preco(con, produto_id: str, preco: float) -> None:
    con.execute(
        "INSERT INTO precos VALUES (?, ?, ?)", (produto_id, preco, agora().isoformat())
    )


def ultimo_post(con, produto_id: str, dias: int):
    """Último post do produto nos últimos `dias` (preço, data) ou None."""
    desde = (agora() - timedelta(days=dias)).isoformat()
    return con.execute(
        "SELECT preco, postado_em FROM posts WHERE produto_id = ? AND postado_em >= ? "
        "ORDER BY postado_em DESC LIMIT 1",
        (produto_id, desde),
    ).fetchone()


def registrar_post(con, produto_id: str, preco: float, destino: str) -> None:
    con.execute(
        "INSERT INTO posts VALUES (?, ?, ?, ?)",
        (produto_id, preco, destino, agora().isoformat()),
    )


def limpar_antigos(con, dias: int) -> None:
    limite = (agora() - timedelta(days=dias)).isoformat()
    con.execute("DELETE FROM precos WHERE coletado_em < ?", (limite,))
    con.execute("DELETE FROM posts WHERE postado_em < ?", (limite,))


def contar_hoje(con, destino: str, inicio_dia_iso: str) -> int:
    return con.execute(
        "SELECT COUNT(*) FROM posts WHERE destino = ? AND postado_em >= ?",
        (destino, inicio_dia_iso),
    ).fetchone()[0]


def salvar_produto(con, p: dict) -> None:
    import json
    con.execute(
        "INSERT OR REPLACE INTO produtos VALUES (?, ?, ?, ?)",
        (p["id"], p["link"], json.dumps(p, ensure_ascii=False), agora().isoformat()),
    )


def produto_por_link(con, link: str):
    import json
    linha = con.execute("SELECT dados FROM produtos WHERE link = ?", (link,)).fetchone()
    return json.loads(linha[0]) if linha else None


def produto_por_id(con, produto_id: str):
    import json
    linha = con.execute("SELECT dados FROM produtos WHERE produto_id = ?", (produto_id,)).fetchone()
    return json.loads(linha[0]) if linha else None


def marcar_aprovado(con, produto_id: str) -> bool:
    cur = con.execute(
        "INSERT OR IGNORE INTO aprovados (produto_id, aprovado_em) VALUES (?, ?)",
        (produto_id, agora().isoformat()),
    )
    return cur.rowcount > 0


def aprovados_sem_video(con, limite: int) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT produto_id FROM aprovados WHERE video_em IS NULL ORDER BY aprovado_em LIMIT ?",
        (limite,),
    )]


def marcar_video_feito(con, produto_id: str) -> None:
    con.execute("UPDATE aprovados SET video_em = ? WHERE produto_id = ?", (agora().isoformat(), produto_id))


def ler_estado(con, chave: str, padrao=None):
    linha = con.execute("SELECT valor FROM estado WHERE chave = ?", (chave,)).fetchone()
    return linha[0] if linha else padrao


def gravar_estado(con, chave: str, valor) -> None:
    con.execute("INSERT OR REPLACE INTO estado VALUES (?, ?)", (chave, str(valor)))
