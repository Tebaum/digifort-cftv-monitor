import sys
import time
import os
import json
from dotenv import load_dotenv
from confluent_kafka import Producer
from tools.digifort_api import DigifortStatusTool


def _criar_producer() -> Producer:
    conf = {
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        "client.id": "digifort-poller-producer",
        "acks": "all",
    }
    api_key = os.getenv("KAFKA_API_KEY")
    api_secret = os.getenv("KAFKA_API_SECRET")
    if api_key and api_secret:
        conf.update({
            "security.protocol": "SASL_SSL",
            "sasl.mechanisms": "PLAIN",
            "sasl.username": api_key,
            "sasl.password": api_secret,
        })
    return Producer(conf)


def _callback_entrega(err, msg):
    if err is not None:
        print(f"[ERRO KAFKA] Falha ao entregar evento: {err}")
    else:
        chave = msg.key().decode("utf-8") if msg.key() else "N/A"
        print(f"[KAFKA OK] Tópico: {msg.topic()} | Partição: {msg.partition()} | Offset: {msg.offset()} | Key: {chave}")


def publicar_ciclo_telemetria(producer: Producer, topic: str):
    tool = DigifortStatusTool()
    dados_json = tool._run(grupo_filtro="TODOS", min_dias_retencao=28.0)
    dados_dict = json.loads(dados_json)

    if "erro" in dados_dict:
        print(f"[ERRO DIGIFORT] {dados_dict['erro']}")
        return

    mudancas = dados_dict.get("mudancas_recentes", [])
    print(f"Coleta concluída. Mudanças de estado detectadas: {len(mudancas)}")

    for evento in mudancas:
        camera_id = str(evento["camera_id"])
        payload = json.dumps(evento, ensure_ascii=False).encode("utf-8")
        producer.produce(
            topic=topic,
            key=camera_id.encode("utf-8"),
            value=payload,
            callback=_callback_entrega,
        )

    producer.flush(timeout=10)


def executar_uma_vez():
    load_dotenv()
    topic = os.getenv("KAFKA_TOPIC", "cftv.telemetria")
    producer = _criar_producer()
    print(f"Iniciando Producer Digifort -> Tópico '{topic}'...")
    publicar_ciclo_telemetria(producer, topic)


def executar_continuo():
    load_dotenv()
    topic = os.getenv("KAFKA_TOPIC", "cftv.telemetria")
    intervalo = int(os.getenv("POLL_INTERVAL_SECONDS", "120"))
    producer = _criar_producer()

    print(f"Producer Digifort em modo contínuo (--headless) -> Tópico '{topic}' | Intervalo: {intervalo}s (Ctrl+C para encerrar)...")
    try:
        while True:
            try:
                publicar_ciclo_telemetria(producer, topic)
            except Exception as e:
                print(f"[ERRO CICLO] Falha inesperada na coleta ({type(e).__name__}): {e}")
            time.sleep(intervalo)
    except KeyboardInterrupt:
        print("\nEncerrando Producer Digifort com segurança...")
    finally:
        producer.flush(timeout=10)


if __name__ == "__main__":
    if "--headless" in sys.argv:
        executar_continuo()
    else:
        executar_uma_vez()