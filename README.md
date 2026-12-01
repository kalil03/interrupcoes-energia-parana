# Carga do subsistema Sul e interrupções da Copel no Paraná

Ciência de Dados · UTFPR · Prof. Eduardo Pena
Daniel Suzuki Naves (RA 2363062), João Pedro Novais Zanusso (RA 2607743) e Kalil Nege (RA 2409020).

A Etapa 2 prepara duas bases diárias entre 01/01/2022 e 16/11/2026. A curva horária original do ONS reúne PR, SC e RS no subsistema Sul. Esse é o recorte para prever o maior valor horário da carga do dia seguinte. A investigação de interrupções usa outra escala: acompanha, no Paraná, os dias em que um mesmo conjunto elétrico da Copel registra interrupções não programadas.

## Executar

Com Python 3.10 e cerca de 4 GB livres para os dados e o ambiente básico, a partir da raiz do repositório:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Abra o [notebook da Etapa 2](notebooks/01_preparacao_dados.ipynb), selecione o kernel da `.venv` e execute as células em ordem. A primeira execução baixa os originais para `data/raw/`. As seguintes reutilizam esses arquivos. Os módulos em `src/` fazem a coleta, o tratamento, a integração e as verificações.

## Bases finais

Os Parquets são gerados localmente em `data/processed/` e ficam fora do Git.

| Arquivo | Cada linha representa | Medida principal |
|---|---|---|
| `carga_sul_d1.parquet` | Um dia de origem D | `carga_max_sul_d1_mwmed` é o máximo das 24 leituras horárias do Sul no dia civil D+1. |
| `interrupcoes_nao_programadas_conjunto_dia.parquet` | Um conjunto elétrico com algum registro no dia | `interrupcoes_nao_programadas` conta os IDs distintos de interrupções não programadas iniciadas no conjunto naquele dia. |

A mesma pasta contém os microdados filtrados, a integração estadual de conferência, a cobertura mensal e o manifesto com hashes dos originais. Uma nova coleta pode trazer revisões publicadas pelas fontes.

## Fontes e decisões

| Fonte | Uso na Etapa 2 |
|---|---|
| [ONS · Curva de carga](https://dados.ons.org.br/dataset/curva-carga) | Agregamos os CSVs horários do Sul por dia. Exigimos 24 horas distintas com carga válida para calcular a média e o máximo. Uma lacuna no dia previsto deixa o alvo ausente. |
| [ANEEL · Interrupções na distribuição](https://dadosabertos.aneel.gov.br/dataset/interrupcoes-de-energia-eletrica-nas-redes-de-distribuicao) | Filtramos a Copel Distribuição pelo CNPJ `04368898000106`. A recorrência conta dias com ao menos uma interrupção não programada por conjunto. |
| [ANEEL · Ocorrências emergenciais](https://dadosabertos.aneel.gov.br/dataset/ocorrencias-emergenciais-nas-redes-de-distribuicao) | Contamos os registros de atendimento pela data de abertura. Eles entram como série separada na integração estadual. |
| [Open-Meteo · ERA5](https://open-meteo.com/en/docs/historical-weather-api) | Calculamos médias simples para Curitiba, Londrina, Maringá, Cascavel e Ponta Grossa. Preservamos também os máximos espaciais de chuva e rajada. O agregado exige os cinco pontos completos. |
| Calendário · biblioteca `holidays` | Para carga, usamos os feriados nacionais e estaduais de PR, SC e RS na data prevista. Para os conjuntos da Copel, usamos o calendário do Paraná na data da interrupção. |

Na ANEEL, removemos duplicatas exatas e preservamos chaves repetidas com conteúdo diferente. Adaptamos os campos que mudaram em 2026 e mantemos o esquema de origem. A duração é atribuída ao dia de início. Durações negativas e quantidades inválidas ficam fora das respectivas medidas. Durações acima de sete dias são marcadas para revisão. A soma de unidades consumidoras afetadas pode incluir a mesma unidade em mais de um registro.

## Como interpretar as lacunas

- **Conjuntos elétricos.** Um dia com registros exclusivamente programados tem zero interrupções não programadas. Um dia sem registro para o conjunto fica fora da tabela. Códigos de conjunto ausentes ou não positivos entram somente na conferência do total da distribuidora.
- **Cobertura.** Na extração de 17/11/2026, a série da Copel chega a 30/09, a carga do ONS a 14/11 e o clima a 10/11. Junho de 2025 está sem registros de interrupções da Copel. Junho de 2026 tem cobertura parcial de ocorrências emergenciais. Antes de comparar períodos, consulte `data/processed/cobertura_mensal.parquet`.
- **Clima e previsão.** As cinco medições paranaenses dão contexto regional. Para usar a reanálise e a carga observada em uma previsão D+1, a modelagem deve respeitar a data em que cada informação ficou disponível.

## Etapa 3 · Investigação com SQL

Execute o [notebook da Etapa 3](notebooks/02_investigacao_sql.ipynb) depois da preparação. O DuckDB lê a base diária, a carga D+1, o painel por conjunto e os microdados da Copel em `data/processed/`.

As seis consultas descrevem a série mensal, comparam os mesmos meses antes e depois de agosto de 2023, investigam extremos de chuva e rajada via ERA5, medem a recorrência por conjunto e analisam a relação da carga do Sul com temperatura e feriados. A comparação principal de interrupções usa 2022–2025. Os testes sobre carga usam dados até 2024.

## Etapa 4 · Previsão da carga do Sul

Execute o [notebook de modelagem](notebooks/03_modelagem.ipynb) com o Parquet de carga D+1 da Etapa 2. O calendário do dia previsto é conhecido antecipadamente. Para simular a disponibilidade histórica, usamos a carga até D−3 e a temperatura dos cinco pontos paranaenses até D−6, sendo D o dia em que a previsão é feita. A extração contém a versão consolidada das séries. O arquivo do ONS não preserva a hora de publicação de cada leitura.

A escolha do modelo e dos atributos usa janelas de validação em 2024. A avaliação usa datas-alvo a partir de janeiro de 2025. Para reproduzir também o TabPFN na CPU, instale as versões abaixo na mesma `.venv`. A primeira execução precisa de internet para obter os pesos públicos de regressão.

```bash
pip install 'torch==2.5.1+cpu' --index-url https://download.pytorch.org/whl/cpu
pip install tabpfn==2.2.1
```
### Desempenho dos Modelos no Teste Cego (2025–2026)

| Modelo | MAE (MWmed) | RMSE (MWmed) | MAPE (%) |
| :--- | :---: | :---: | :---: |
| **Ridge** | **756,36** | **1008,42** | **4,39%** |
| **LightGBM** | 758,45 | 1021,89 | 4,38% |
| **TabPFN** | 767,32 | 1029,76 | 4,46% |
| **Random Forest** | 780,52 | 1073,81 | 4,51% |
| *Média de 4 semanas (Baseline)* | 888,01 | 1234,60 | 5,15% |
| *Semana anterior (Baseline)* | 886,58 | 1224,25 | 5,16% |

* **Conclusão:** O **LightGBM** completo reduziu o erro médio absoluto em **129,6 MWmed** em relação ao melhor baseline histórico. A **Regressão Ridge** apresentou desempenho estatisticamente equivalente, despontando como modelo linear de alta interpretabilidade.
