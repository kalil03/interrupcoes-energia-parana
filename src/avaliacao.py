"""Erros de previsão de carga no período de teste."""

import numpy as np
import pandas as pd


def comparar(previsoes):
    real = previsoes.alvo
    modelos = previsoes.drop(columns=["alvo", "tipo_dia"])
    erro = modelos.sub(real, axis=0)
    return pd.DataFrame({
        "MAE": erro.abs().mean(),
        "RMSE": np.sqrt(erro.pow(2).mean()),
        "MAPE (%)": 100 * erro.abs().div(real, axis=0).mean(),
    })


def erros_por_tipo(previsoes, modelo):
    """Viés positivo indica superestimativa."""
    erro = previsoes[modelo] - previsoes.alvo
    dados = previsoes.assign(erro=erro, erro_abs=erro.abs())
    return dados.groupby("tipo_dia").agg(
        dias=("erro", "size"), MAE=("erro_abs", "mean"), viés=("erro", "mean")
    )


def vantagem_sobre_referencia(previsoes, modelo, referencia):
    """IC do ganho médio em erro absoluto; erros diários com correção HAC de 7 dias."""
    import statsmodels.api as sm

    erro_ref = (previsoes.alvo - previsoes[referencia]).abs()
    erro_modelo = (previsoes.alvo - previsoes[modelo]).abs()
    diferenca = erro_ref - erro_modelo
    ajuste = sm.OLS(diferenca, np.ones(len(diferenca))).fit(
        cov_type="HAC", cov_kwds={"maxlags": 7}
    )
    limite_inferior, limite_superior = ajuste.conf_int().iloc[0]
    return diferenca.mean(), limite_inferior, limite_superior


def grafico_previsao(previsoes, modelo, referencia):
    import matplotlib.pyplot as plt

    fig, eixos = plt.subplots(2, 1, figsize=(9, 5), layout="constrained")
    series = previsoes[["alvo", modelo, referencia]].rename(columns={"alvo": "Observado"})
    semanas = series.resample("W-SUN").mean().where(series.resample("W-SUN").count().eq(7))
    for eixo, dados, titulo in [
        (eixos[0], semanas, "Teste completo · média semanal dos máximos diários"),
        (eixos[1], series.loc["2025-12-15":"2026-01-10"], "Natal e Ano-Novo · máximos diários"),
    ]:
        for coluna, cor in zip(dados, ["#242424", "#146c94", "#bd7840"]):
            eixo.plot(dados.index, dados[coluna], label=coluna, color=cor, linewidth=1.4)
        eixo.set(title=titulo, ylabel="MWmed")
        eixo.grid(axis="y", alpha=0.2)
        eixo.spines[["top", "right"]].set_visible(False)
    eixos[0].legend(ncol=3, frameon=False)
    plt.show()
