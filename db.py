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
