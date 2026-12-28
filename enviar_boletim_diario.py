import sqlite3
from datetime import datetime
from dotenv import load_dotenv
from tools.notificador_telegram import enviar_documento_telegram

DB_PATH = "data/telemetria_estado.db"
HTML_PATH = "boletim_cftv.html"


def _resumo_banco() -> dict:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    total = cur.execute("SELECT COUNT(*) FROM estado_dispositivos").fetchone()[0]
    online = cur.execute(
        "SELECT COUNT(*) FROM estado_dispositivos WHERE status_atual = 'ONLINE'"
    ).fetchone()[0]
    offline = cur.execute(
        "SELECT camera_nome, unidade FROM estado_dispositivos WHERE status_atual = 'OFFLINE'"
    ).fetchall()
    retencao = cur.execute(
        "SELECT camera_nome, unidade FROM estado_dispositivos WHERE status_atual = 'RETENCAO_BAIXA'"
    ).fetchall()
    falso = cur.execute(
        "SELECT camera_nome, unidade FROM estado_dispositivos WHERE status_atual = 'FALSO_ONLINE'"
    ).fetchall()
    conn.close()
    return {
        "total": total,
        "online": online,
        "offline": offline,
        "retencao": retencao,
        "falso": falso,
    }


def main():
    load_dotenv()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    r = _resumo_banco()
    pct = (r["online"] / r["total"] * 100) if r["total"] else 0

    linhas = [
        f"📊 <b>RESUMO DIÁRIO CFTV — {agora}</b>",
        f"• Online: <b>{r['online']}/{r['total']}</b> ({pct:.1f}%)",
        f"• Offline: <b>{len(r['offline'])}</b> | Falso Online: <b>{len(r['falso'])}</b> | Retenção baixa: <b>{len(r['retencao'])}</b>",
    ]

    if r["offline"]:
        cams = ", ".join(c[0] for c in r["offline"][:8])
        linhas.append(f"\n🔴 <b>Offline:</b> {cams}")
    if r["retencao"]:
        cams = ", ".join(c[0] for c in r["retencao"][:8])
        linhas.append(f"🟡 <b>Retenção baixa:</b> {cams}")

    legenda = "\n".join(linhas)
    enviar_documento_telegram(HTML_PATH, legenda=legenda)


if __name__ == "__main__":
    main()