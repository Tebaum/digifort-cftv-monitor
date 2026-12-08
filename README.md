# 📹 Digifort CFTV Monitor — Auditoria Event-Driven com Kafka e CrewAI

Sistema multiagente orientado a eventos desenvolvido em **Python**, **Apache Kafka**, **SQLite** e **CrewAI** para monitoramento contínuo, detecção de transições de estado, cálculo de MTTR e auditoria automatizada de telemetria e retenção em disco de servidores **Digifort Enterprise**, com geração de dashboard HTML interativo para operação de NOC.

O projeto utiliza uma **arquitetura híbrida determinística e desacoplada**: um coletor em Python consulta a API HTTP nativa do Digifort, persiste o histórico de estados em **SQLite** para detectar mudanças reais e publica eventos particionados por câmera em um broker **Apache Kafka (modo KRaft)**. Um consumidor assíncrono agrupa incidentes em *micro-batches* e aciona agentes de IA locais (via **Ollama**), eliminando alucinações, reprocessamentos desnecessários e dependência de APIs externas.

---

## 🚀 Funcionalidades Principais

- **Coleta Determinística via API HTTP:** Integração direta com os endpoints `/Interface/Cameras/GetCameras`, `/Interface/Cameras/GetStatus` e `/Interface/Cameras/GetGroups` do Digifort Enterprise.
- **Persistência de Estado e MTTR (`StateStore`):** Banco SQLite local (`data/telemetria_estado.db`) com validação de contratos via **Pydantic**, rastreando histórico de quedas, duração exata de indisponibilidade, cálculo de MTTR (tempo médio de recuperação), detecção de transições (`mudou_agora`) e selo visual `NOVO` para incidentes recentes.
- **Mensageria Orientada a Eventos (Apache Kafka):**
  - **Producer (`producers/digifort_poller.py`):** Publica apenas mudanças reais de estado no tópico `cftv.telemetria` utilizando `camera_id` como chave de partição para garantir ordenação cronológica por dispositivo.
  - **Consumer em Micro-Batch (`consumers/ai_analyst.py`):** Consome eventos em janelas de 5 segundos (`consumer.consume`), consolida falhas simultâneas por unidade, realiza *commit* manual de offset após a análise e atualiza automaticamente o dashboard HTML.
- **Resolução Dinâmica de Hierarquia:** Mapeia automaticamente os UUIDs de grupos para a árvore completa de unidades/regionais cadastradas no servidor, sem configurações fixas no código.
- **Diagnóstico Diferenciado de Falhas:**
  - **Incidentes Críticos:** Identifica quedas totais ou majoritárias por unidade/grupo (sugerindo falha de link de dados, túnel VPN ou NVR/switch local) e câmeras em estado *Falso Online* (conectadas, mas sem gravação em disco).
  - **Falhas Pontuais:** Isola câmeras offline individuais em unidades operacionais (indicando falha de hardware, cabeamento ou porta PoE).
- **Auditoria de Retenção em Disco:** Converte `RecordingHours` em dias reais gravados e sinaliza dispositivos ativos abaixo do SLA configurado (padrão de **28 dias** para metas de 30 dias).
- **Dashboard HTML Interativo (`boletim_cftv.html`):** Painel visual em modo escuro com KPIs consolidados, cartões por grupo/cliente, filtro dinâmico em JavaScript, duração de indisponibilidade, barras de retenção e parecer técnico estruturado dos agentes.
- **Inferência 100% Local (Ollama):** Configurado para rodar localmente em GPU (`qwen3:8b`), garantindo privacidade total dos dados operacionais e ausência de *rate limits*.

---

## 🏗️ Arquitetura do Projeto

```text
digifort-cftv-monitor/
├── agents/
│   ├── inspetor_digifort.jsonc   # Agente auditor de telemetria e retenção
│   └── operador_noc.jsonc        # Agente redator do boletim técnico
├── consumers/
│   └── ai_analyst.py             # Consumer Kafka (micro-batching, CrewAI e update HTML)
├── core/
│   ├── schemas.py                # Modelos tipados e contratos de eventos (Pydantic)
│   └── state_store.py            # Persistência de estado, delta e MTTR (SQLite)
├── producers/
│   └── digifort_poller.py        # Producer Kafka (coleta Digifort + filtro de mudanças)
├── tools/
│   ├── __init__.py
│   ├── digifort_api.py           # Coleta, cruzamento e cálculo determinístico
│   └── dashboard_html.py         # Gerador do dashboard HTML interativo
├── crew.jsonc                    # Orquestração declarativa sequencial da Crew
├── docker-compose.yml            # Cluster Apache Kafka 3.9 (KRaft) + Kafka UI local
├── main.py                       # Execução monolítica sob demanda (suporta --headless)
├── .env.example                  # Modelo de variáveis de ambiente
├── .gitignore                    # Bloqueio de credenciais, SQLite, dumps e relatórios
└── pyproject.toml                # Dependências gerenciadas via uv
```

### Fluxo Orientado a Eventos (v2)

```text
[API Digifort] ──▶ [digifort_poller.py] ──▶ [SQLite StateStore]
                                                    │ (apenas mudanças de estado)
                                                    ▼
[boletim_cftv.html] ◀── [ai_analyst.py (CrewAI)] ◀── [Apache Kafka: cftv.telemetria]
```

1. **Coleta & Estado:** O `producers/digifort_poller.py` consulta a API do Digifort e compara o estado atual com o histórico gravado no SQLite (`core/state_store.py`).
2. **Publicação Particionada:** Apenas dispositivos que sofreram transição de status (ex.: `ONLINE` $\rightarrow$ `OFFLINE` ou recuperação) são publicados no tópico `cftv.telemetria` com `key=camera_id`.
3. **Consumo em Lote & IA:** O `consumers/ai_analyst.py` agrupa os eventos recebidos em janelas de 5 segundos, aciona os agentes locais (`inspetor_digifort` e `operador_noc` via Ollama) para correlacionar quedas por unidade, reescreve o `boletim_cftv.html` e confirma o offset manualmente no Kafka.

---

## 🛠️ Pré-requisitos

- **Python 3.11+**
- **[`uv`](https://docs.astral.sh/uv/)** (gerenciador de pacotes e ambientes virtuais)
- **Docker / Docker Compose** (para o broker Apache Kafka em modo KRaft e Kafka UI)
- **[Ollama](https://ollama.com/)** instalado localmente (validado com `qwen3:8b` em GPU com 8 GB de VRAM)
- Acesso de rede/VPN à porta HTTP da API do Digifort Enterprise (padrão `8601`) com usuário habilitado para leitura de interface (`GetCameras`, `GetStatus`, `GetGroups`)

---

## ⚙️ Instalação e Configuração

### 1. Clone o repositório e instale as dependências

```bash
git clone https://github.com/Tebaum/digifort-cftv-monitor
cd digifort-cftv-monitor
uv sync
```

### 2. Configure o modelo local no Ollama

Baixe o modelo `qwen3:8b` e crie o perfil customizado com janela de contexto ampliada (`12k`) e temperatura baixa (`0.1`) para maior fidelidade aos dados:

```powershell
ollama pull qwen3:8b

@"
FROM qwen3:8b
PARAMETER num_ctx 12288
PARAMETER num_predict 8192
PARAMETER temperature 0.1
"@ | Out-File -Encoding ascii Modelfile-cftv8b

ollama create qwen3-cftv -f Modelfile-cftv8b
```

*(Opcional para GPUs com 8 GB de VRAM)* Ative a compressão de cache KV no Windows para manter 100% do processamento na GPU:

```powershell
setx OLLAMA_FLASH_ATTENTION 1
setx OLLAMA_KV_CACHE_TYPE q8_0
```

### 3. Configure as variáveis de ambiente

Copie o arquivo `.env.example` para `.env` e preencha com os dados do seu ambiente:

```bash
cp .env.example .env
```

Exemplo de configuração no `.env`:

```ini
# Configuração do LLM Local (Ollama compatível com OpenAI API)
OPENAI_API_BASE=http://localhost:11434/v1
OPENAI_API_KEY=ollama
MODEL=openai/qwen3-cftv
CREWAI_TRACING_ENABLED=false

# Configuração da API HTTP do Digifort Enterprise
DIGIFORT_URL=http://IP_DO_SERVIDOR:8601
DIGIFORT_SERVER_NAME=Servidor Digifort Principal
DIGIFORT_USER=usuario_leitura_api
DIGIFORT_PASS=senha_segura
DIGIFORT_TIMEOUT=15

# Configuração do Apache Kafka (Local KRaft ou Confluent Cloud)
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
KAFKA_TOPIC=cftv.telemetria
KAFKA_GROUP_ID=cg-crewai-noc
```

---

## ▶️ Como Executar

### Modo 1: Arquitetura Orientada a Eventos (Kafka + Micro-Batch)

1. **Suba o cluster Kafka e o Kafka UI (painel web em `http://localhost:8080`):**
   ```bash
   docker compose up -d
   ```

2. **Terminal 1 — Inicie o Consumer (Agente Analista NOC):**
   ```bash
   uv run python -m consumers.ai_analyst
   ```

3. **Terminal 2 — Execute o Producer (Coletor de Telemetria):**
   ```bash
   uv run python -m producers.digifort_poller
   ```

4. **Para pausar o ambiente Kafka ao finalizar os testes (sem perder tópicos/offsets):**
   ```bash
   docker compose stop
   ```

### Modo 2: Execução Direta / Auditoria Completa sob Demanda

Para gerar uma auditoria completa imediata sem mensageria (ou em modo silencioso para agendadores de tarefas):

```bash
# Gera o dashboard e abre automaticamente no navegador
uv run python main.py

# Gera apenas os arquivos HTML/Markdown sem abrir janela (ideal para cron/Task Scheduler)
uv run python main.py --headless
```

---

## 🔒 Segurança e Boas Práticas

- **Zero Hardcoding:** Nenhuma credencial, endereço IP, topologia ou identificação de ambiente é armazenada no código-fonte ou nas definições dos agentes.
- **Proteção de Saídas, Estado e Dumps:** O `.gitignore` bloqueia arquivos `.env*`, o diretório `data/` (banco SQLite), dumps `.json`, perfis temporários `Modelfile*` e relatórios gerados (`boletim_*.html` e `boletim_*.md`), impedindo vazamento acidental de inventário em commits.
- **Processamento Local:** Toda a inferência dos agentes ocorre localmente via Ollama, sem envio de telemetria operacional para serviços externos.
- **Travamento Anti-Alucinação:** Toda contagem, cálculo de MTTR, conversão de horas para dias e agrupamento topológico é executado de forma determinística em Python antes da inferência do LLM.