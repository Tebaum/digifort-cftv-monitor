import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path("data/telemetria_estado.db")


def formatar_duracao(minutos: int) -> str:
    if minutos < 1:
        return "Agora"
    if minutos < 60:
        return f"{minutos}m"
    horas, mins = divmod(minutos, 60)
    if horas < 24:
        return f"{horas}h {mins:02d}m"
    dias, hrs = divmod(horas, 24)
    return f"{dias}d {hrs}h"


class StateStore:
    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self._criar_tabelas()

    def _criar_tabelas(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS estado_dispositivos (
                camera_id TEXT PRIMARY KEY,
                unidade TEXT,
                camera_nome TEXT,
                status_atual TEXT,
                desde_quando TEXT,
                ultima_verificacao TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS historico_transicoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id TEXT,
                unidade TEXT,
                camera_nome TEXT,
                status_anterior TEXT,
                status_novo TEXT,
                duracao_anterior_min INTEGER,
                ocorrido_em TEXT
            )
        """)
        self.conn.commit()

    def registrar_e_comparar(
        self, camera_id: str, unidade: str, nome: str, novo_status: str
    ) -> tuple[str | None, int, bool]:
        """Retorna (status_anterior, minutos_no_estado_atual, mudou_agora)."""
        agora = datetime.now()
        cur = self.conn.execute(
            "SELECT status_atual, desde_quando FROM estado_dispositivos WHERE camera_id = ?",
            (camera_id,),
        )
        row = cur.fetchone()

        if row is None:
            self.conn.execute(
                "INSERT INTO estado_dispositivos VALUES (?, ?, ?, ?, ?, ?)",
                (camera_id, unidade, nome, novo_status, agora.isoformat(), agora.isoformat()),
            )
            self.conn.commit()
            return None, 0, False

        status_anterior, desde_str = row
        desde = datetime.fromisoformat(desde_str)
        minutos_no_estado = max(0, int((agora - desde).total_seconds() // 60))

        if status_anterior != novo_status:
            self.conn.execute(
                """
                INSERT INTO historico_transicoes
                (camera_id, unidade, camera_nome, status_anterior, status_novo, duracao_anterior_min, ocorrido_em)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (camera_id, unidade, nome, status_anterior, novo_status, minutos_no_estado, agora.isoformat()),
            )
            self.conn.execute(
                "UPDATE estado_dispositivos SET unidade=?, camera_nome=?, status_atual=?, desde_quando=?, ultima_verificacao=? WHERE camera_id=?",
                (unidade, nome, novo_status, agora.isoformat(), agora.isoformat(), camera_id),
            )
            self.conn.commit()
            return status_anterior, 0, True

        self.conn.execute(
            "UPDATE estado_dispositivos SET unidade=?, camera_nome=?, ultima_verificacao=? WHERE camera_id=?",
            (unidade, nome, agora.isoformat(), camera_id),
        )
        self.conn.commit()
        return status_anterior, minutos_no_estado, False

    def fechar(self):
        self.conn.close()