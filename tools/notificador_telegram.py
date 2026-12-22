import os
import json
import urllib.request
import urllib.error


def enviar_alerta_telegram(mensagem: str) -> bool:
    """Envia uma mensagem formatada via Telegram Bot API.

    Retorna True em caso de sucesso, False se não estiver configurado ou falhar.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        print(" -> [TELEGRAM] Desativado (TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID ausente no .env).")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    # Limite da API do Telegram é 4096 caracteres por mensagem
    texto_seguro = mensagem if len(mensagem) <= 4000 else mensagem[:3997] + "..."

    payload = json.dumps({
        "chat_id": chat_id,
        "text": texto_seguro,
        "disable_web_page_preview": True,
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                print(" -> [TELEGRAM] Alerta enviado com sucesso.")
                return True
            print(f" -> [TELEGRAM] Resposta inesperada: HTTP {resp.status}")
            return False
    except urllib.error.HTTPError as e:
        print(f" -> [TELEGRAM] Erro HTTP ao enviar alerta: {e.code}")
        return False
    except Exception as e:
        print(f" -> [TELEGRAM] Falha ao enviar alerta: {type(e).__name__}")
        return False