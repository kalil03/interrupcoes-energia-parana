"""Erros de previsão de carga no período de teste."""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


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

def grafico_real_vs_previsto(previsoes, modelo):
    """Gera dispersão entre carga real e prevista com linha ideal de 45 graus."""

    real = previsoes["alvo"]
    pred = previsoes[modelo]

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.scatter(real, pred, alpha=0.35, edgecolors="none", s=25, color="#1f77b4", label="Dias de teste")
    
    lim_min = min(real.min(), pred.min()) * 0.95
    lim_max = max(real.max(), pred.max()) * 1.05
    ax.plot([lim_min, lim_max], [lim_min, lim_max], "k--", lw=1.5, label="Previsão ideal (45°)")

    ax.set_title(f"Aderência da Previsão no Teste · {modelo}", fontsize=11, fontweight="bold")
    ax.set_xlabel("Carga Máxima Real (MWmed)", fontsize=10)
    ax.set_ylabel("Carga Máxima Prevista (MWmed)", fontsize=10)
    ax.set_xlim(lim_min, lim_max)
    ax.set_ylim(lim_min, lim_max)
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper left", fontsize=9)
    plt.tight_layout()
    plt.show()


def grafico_importancia_atributos(modelo_ajustado, nomes_colunas, top_n=10):
    """Exibe as top N variáveis mais importantes de um modelo baseado em árvores."""

    if hasattr(modelo_ajustado, "feature_importances_"):
        importancias = modelo_ajustado.feature_importances_
    elif hasattr(modelo_ajustado, "named_steps") and hasattr(modelo_ajustado.named_steps.get("ridge", None), "coef_"):
        importancias = np.abs(modelo_ajustado.named_steps["ridge"].coef_)
    else:
        return

    df_imp = pd.Series(importancias, index=nomes_colunas).sort_values(ascending=True).tail(top_n)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    df_imp.plot(kind="barh", ax=ax, color="#2ca02c", edgecolor="black", alpha=0.8)
    ax.set_title(f"Top {top_n} Atributos mais Relevantes para a Previsão", fontsize=11, fontweight="bold")
    ax.set_xlabel("Importância Relativa", fontsize=10)
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.show()