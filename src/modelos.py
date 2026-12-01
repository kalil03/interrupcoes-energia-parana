"""Ajuste com quatro janelas trimestrais de validação em 2024."""

import warnings

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .atributos import ATRASO_CARGA, CENARIOS, INICIO_VALIDACAO, INICIO_TESTE

BASELINES = {"Semana anterior": "b1_d7", "Média de 4 semanas": "b2_media4"}
GRADES = {
    "Ridge": [{"alpha": a} for a in (1, 10, 100)],
    "Random Forest": [{"min_samples_leaf": n} for n in (3, 12)],
    "LightGBM": [{"num_leaves": n} for n in (7, 15)],
}
COMPLETO = "Básico + feriados + clima"


def _treino_disponivel(tabela, avaliacao):
    data_limite = avaliacao.index.min() - pd.Timedelta(days=ATRASO_CARGA)
    return tabela.loc[tabela.data_alvo.le(data_limite)]


def janelas(tabela):
    cortes = pd.date_range(INICIO_VALIDACAO, INICIO_TESTE, freq="QS")
    for inicio, fim in zip(cortes[:-1], cortes[1:]):
        validacao = tabela.loc[tabela.data_alvo.ge(inicio) & tabela.data_alvo.lt(fim)]
        if validacao.empty:
            raise ValueError(f"Sem observações no trimestre iniciado em {inicio.date()}.")
        yield _treino_disponivel(tabela, validacao), validacao


def _prever(nome, parametros, colunas, treino, avaliacao):
    if nome == "Ridge":
        modelo = make_pipeline(StandardScaler(), Ridge(**parametros))
    elif nome == "Random Forest":
        modelo = RandomForestRegressor(n_estimators=80, random_state=42, n_jobs=2, **parametros)
    elif nome == "LightGBM":
        modelo = LGBMRegressor(n_estimators=120, learning_rate=0.05, n_jobs=2,
                               random_state=42, verbosity=-1, **parametros)
    elif nome == "TabPFN":
        import torch
        from tabpfn import TabPFNRegressor

        torch.set_num_threads(2)
        modelo = TabPFNRegressor(device="cpu", n_estimators=1, random_state=42)
        treino = treino.tail(365)
    else:
        raise ValueError(f"Modelo desconhecido: {nome}")

    with warnings.catch_warnings():
        if nome == "TabPFN":
            warnings.filterwarnings("ignore", message="Running on CPU with more than 200 samples may be slow.*",
                                    category=UserWarning, module="tabpfn.regressor")
        modelo.fit(treino[colunas], treino.alvo / treino.nivel)
        previsto = modelo.predict(avaliacao[colunas])
    return previsto * avaliacao.nivel.to_numpy()


def _mae_janelas(nome, parametros, colunas, divisoes):
    erros = []
    for treino, validacao in divisoes:
        pred = _prever(nome, parametros, colunas, treino, validacao)
        erros.extend(np.abs(validacao.alvo.to_numpy() - pred))
    return np.mean(erros)


def validar(tabela):
    inicio_teste = tabela.loc[tabela.conjunto.eq("teste")]
    dev = _treino_disponivel(tabela, inicio_teste)
    divisoes = list(janelas(dev))
    validacao = pd.concat([v for _, v in divisoes])
    linhas = []
    for nome, coluna in BASELINES.items():
        mae = (validacao.alvo - validacao[coluna]).abs().mean()
        linhas.append((nome, "Referência", mae, {}))

    for nome, grade in GRADES.items():
        for cenario, colunas in CENARIOS.items():
            opcoes = [(_mae_janelas(nome, p, colunas, divisoes), p) for p in grade]
            mae, parametros = min(opcoes, key=lambda resultado: resultado[0])
            linhas.append((nome, cenario, mae, parametros))

    try:
        mae = _mae_janelas("TabPFN", {}, CENARIOS[COMPLETO], divisoes)
    except Exception as erro:
        status_tabpfn = f"{type(erro).__name__}: {erro}"
    else:
        linhas.append(("TabPFN", COMPLETO, mae, {}))
        status_tabpfn = "Executado em CPU com até 365 dias recentes de treino por janela."

    resultados = pd.DataFrame(linhas, columns=["modelo", "cenario", "mae_validacao", "parametros"])
    ordenados = resultados.sort_values("mae_validacao", kind="stable")
    referencias = ordenados.modelo.isin(BASELINES)
    melhor = ordenados.loc[~referencias].iloc[0]
    return {
        "validacao": resultados,
        "modelo": melhor.modelo,
        "cenario": melhor.cenario,
        "baseline": ordenados.loc[referencias, "modelo"].iloc[0],
        "modelo_cenarios": ordenados.loc[ordenados.modelo.isin(GRADES), "modelo"].iloc[0],
        "tabpfn": status_tabpfn,
    }


def _previsoes_finais(tabela, configuracoes, por_cenario):
    teste = tabela.loc[tabela.conjunto.eq("teste")]
    treino = _treino_disponivel(tabela, teste)
    saida = teste.set_index("data_alvo")[["alvo", "tipo_dia"]].copy()
    for linha in configuracoes.itertuples():
        coluna = linha.cenario if por_cenario else linha.modelo
        if linha.modelo in BASELINES:
            saida[coluna] = teste[BASELINES[linha.modelo]].to_numpy()
        else:
            saida[coluna] = _prever(linha.modelo, linha.parametros, CENARIOS[linha.cenario], treino, teste)
    return saida


def prever_teste(tabela, ajuste):
    validacao = ajuste["validacao"]
    melhores = validacao.loc[validacao.groupby("modelo", sort=False).mae_validacao.idxmin()]
    return _previsoes_finais(tabela, melhores, por_cenario=False)


def prever_cenarios(tabela, ajuste):
    validacao = ajuste["validacao"]
    familia = validacao.loc[validacao.modelo.eq(ajuste["modelo_cenarios"])]
    return _previsoes_finais(tabela, familia, por_cenario=True)
