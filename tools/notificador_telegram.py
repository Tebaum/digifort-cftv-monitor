import os
import requests


def _get_telegram_creds() -> tuple[str | None, str | None]:
    return os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")


def enviar_alerta_telegram(mensagem: str, parse_mode: str = "HTML") -> bool:
    token, chat_id = _get_telegram_creds()
    if not token or not chat_id:
        print("[TELEGRAM] Credenciais ausentes no .env.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": mensagem,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    try:
        resp = requests.post(url, json=payload, timeout=15)
        resp.raise_for_status()
        return True
    except Exception as e:
        print(f"[TELEGRAM] Erro ao enviar mensagem: {e}")
        return False


def enviar_documento_telegram(caminho_arquivo: str, legenda: str = "") -> bool:
    """Envia o boletim_cftv.html (ou outro arquivo) direto no grupo."""
    token, chat_id = _get_telegram_creds()
    if not token or not chat_id:
        print("[TELEGRAM] Credenciais ausentes no .env.")
        return False

    if not os.path.exists(caminho_arquivo):
        print(f"[TELEGRAM] Arquivo não encontrado: {caminho_arquivo}")
        return False

    url = f"https://api.telegram.org/bot{token}/sendDocument"
    try:
        with open(caminho_arquivo, "rb") as f:
            resp = requests.post(
                url,
                data={
                    "chat_id": chat_id,
                    "caption": legenda,
                    "parse_mode": "HTML",
                },
                files={"document": (os.path.basename(caminho_arquivo), f, "text/html")},
                timeout=30,
            )
        resp.raise_for_status()
        return True
    except Exception as e:
        print(f"[TELEGRAM] Erro ao enviar documento: {e}")
        return False