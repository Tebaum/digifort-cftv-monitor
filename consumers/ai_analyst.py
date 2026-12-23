import os
import json
from collections import defaultdict
from datetime import datetime
from dotenv import load_dotenv
from confluent_kafka import Consumer, KafkaError
from crewai.project.crew_loader import load_crew
from tools.digifort_api import DigifortStatusTool
from tools.dashboard_html import gerar_dashboard_html
from tools.notificador_telegram import enviar_alerta_telegram
from crewai import LLM

def _criar_llm_rapido() -> LLM:
    return LLM(
        model=os.getenv("MODEL", "openai/nvidia/nemotron-3.5-lightning-30b-a3b"),
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        timeout=60,
    )


def _criar_consumer() -> Consumer:
    conf = {
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        "group.id": os.getenv("KAFKA_GROUP_ID", "cg-crewai-noc"),
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,  # Commit manual somente após concluir a análise
        "max.poll.interval.ms": 600000,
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
    return Consumer(conf)


def _agrupar_por_unidade(eventos: list[dict]) -> dict:
    """Consolida eventos do lote por unidade para facilitar o diagnóstico de queda em massa."""
    por_unidade = defaultdict(list)
    for ev in eventos:
        por_unidade[ev.get("unidade", "GERAL")].append({
            "camera_id": ev.get("camera_id"),
            "camera_nome": ev.get("camera_nome"),
            "status_anterior": ev.get("status_anterior"),
            "status_atual": ev.get("status_atual"),
            "dias_gravados": ev.get("dias_gravados"),
            "tempo_formatado": ev.get("tempo_formatado"),
        })
    return dict(por_unidade)


def _atualizar_dashboard(parecer_ia_md: str, data_hora: str):
    """Consulta o estado consolidado atual e reescreve o boletim_cftv.html."""
    try:
        tool = DigifortStatusTool()
        dados_json = tool._run(grupo_filtro="TODOS", min_dias_retencao=28.0)
        dados_dict = json.loads(dados_json)
        if "erro" not in dados_dict:
            caminho = gerar_dashboard_html(
                dados_dict=dados_dict,
                data_hora=data_hora,
                parecer_ia_md=parecer_ia_md,
                caminho_saida="boletim_cftv.html",
            )
            print(f" -> Dashboard atualizado automaticamente: '{caminho}'")
    except Exception as e:
        print(f" -> [AVISO] Falha ao atualizar dashboard HTML: {type(e).__name__}")


def escutar_eventos(janela_segundos: float = 5.0, max_lote: int = 100):
    load_dotenv()
    topico = os.getenv("KAFKA_TOPIC", "cftv.telemetria")
    modelo_ativo = os.getenv("MODEL", "LLM configurado")
    consumer = _criar_consumer()
    consumer.subscribe([topico])

    ultimo_parecer_md = (
        "### Status do Lote\n"
        "Nenhum incidente crítico registrado neste lote. "
        "As câmeras recuperadas já foram atualizadas no painel."
    )

    print(f"Consumer NOC ativo no grupo '{os.getenv('KAFKA_GROUP_ID', 'cg-crewai-noc')}' escutando '{topico}'...")
    print(f"Modo Micro-Batching: janela de {janela_segundos}s | Commit manual ativo (Ctrl+C para encerrar)...\n")

    try:
        while True:
            # Coleta até 'max_lote' mensagens acumuladas em até 'janela_segundos'
            mensagens = consumer.consume(num_messages=max_lote, timeout=janela_segundos)
            if not mensagens:
                continue

            eventos_validos = []
            for msg in mensagens:
                if msg.error():
                    if msg.error().code() != KafkaError._PARTITION_EOF:
                        print(f"[ERRO CONSUMER] {msg.error()}")
                    continue
                try:
                    eventos_validos.append(json.loads(msg.value().decode("utf-8")))
                except json.JSONDecodeError:
                    print("[AVISO] Mensagem inválida ignorada (JSON malformado).")

            if not eventos_validos:
                continue

            incidentes = [
                ev for ev in eventos_validos
                if ev.get("status_atual") in ("OFFLINE", "FALSO_ONLINE", "RETENCAO_BAIXA")
            ]
            recuperacoes = [
                ev for ev in eventos_validos
                if ev.get("status_atual") == "ONLINE"
            ]

            print(f"\n[LOTE RECEBIDO] {len(eventos_validos)} evento(s) | {len(incidentes)} incidente(s) | {len(recuperacoes)} recuperação(ões)")

            for rec in recuperacoes:
                print(f"   [OK] Recuperação: {rec.get('camera_nome')} ({rec.get('unidade')}) voltou para ONLINE.")

            agora = datetime.now().strftime("%d/%m/%Y - %H:%M")

            if incidentes:
                payload_lote = {
                    "total_incidentes_no_lote": len(incidentes),
                    "unidades_afetadas": _agrupar_por_unidade(incidentes),
                    "recuperacoes_recentes": [r.get("camera_nome") for r in recuperacoes],
                }

                print(f" -> Acionando CrewAI ({modelo_ativo}) para correlacionar {len(incidentes)} incidente(s) em lote...")

                try:
                    crew, _ = load_crew("crew.jsonc")
                    llm_config = _criar_llm_rapido()
                    for agent in crew.agents:
                        agent.llm = llm_config

                    resultado = crew.kickoff(
                        inputs={
                            "data_hora_atual": agora,
                            "dados_digifort": json.dumps(payload_lote, ensure_ascii=False),
                        }
                    )
                    parecer_md = str(resultado.raw)
                    ultimo_parecer_md = parecer_md
                    print("\n--- DIAGNÓSTICO CONSOLIDADO DO LOTE (NOC) ---")
                    print(parecer_md)
                    print("---------------------------------------------\n")
                    _atualizar_dashboard(parecer_md, agora)
                    enviar_alerta_telegram(
                        f"🚨 [NOC DIGIFORT - {agora}]\n"
                        f"Incidentes no lote: {len(incidentes)} | Recuperações: {len(recuperacoes)}\n\n"
                        f"{parecer_md}"
                    )
                except Exception as e:
                    print(f"[ERRO LLM] Falha ao processar lote ({type(e).__name__}): {e}")
            elif recuperacoes:
                nomes_recuperadas = ", ".join(r.get("camera_nome", "N/A") for r in recuperacoes)
                print(f" -> Sem novos incidentes. Atualizando dashboard com recuperações (sem acionar LLM)...")
                _atualizar_dashboard(
                    f"{ultimo_parecer_md}\n\n---\n**Recuperações recentes ({agora}):** {nomes_recuperadas}.",
                    agora,
                )
                enviar_alerta_telegram(
                    f"✅ [NOC DIGIFORT - {agora}]\n"
                    f"Recuperação de câmera(s): {nomes_recuperadas} voltaram para ONLINE."
                )

            # Confirma o offset no Kafka somente após processar todo o lote com segurança
            consumer.commit(asynchronous=False)
            print(" -> Offset confirmado no Kafka. Aguardando próximo lote...\n")

    except KeyboardInterrupt:
        print("\nEncerrando Consumer NOC com segurança...")
    finally:
        consumer.close()


if __name__ == "__main__":
    escutar_eventos()