"""Gráficos da Etapa 3."""
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .banco import INICIO_ESQUEMA_2026, PRIVATIZACAO

CORES = {"1 antes": "tab:blue", "2 depois": "tab:orange", "3 em 2026 (esquema novo)": "tab:gray"}
PRIV = pd.Timestamp(PRIVATIZACAO)

plt.rcParams.update({
    "figure.figsize": (10, 4), "figure.dpi": 110,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.3,
    "axes.titleweight": "bold", "legend.frameon": False,
})


def _privatizacao(eixo, rotulo=True):
    """Linha da privatização e fundo levemente sombreado no período anterior."""
    inicio, _ = eixo.get_xlim()
    priv = mdates.date2num(PRIV)
    eixo.axvspan(inicio, priv, color="tab:blue", alpha=0.05, lw=0)
    eixo.axvline(priv, color="tab:red", ls="--", lw=1.2, label="privatização (ago/2023)" if rotulo else None)
    eixo.set_xlim(left=inicio)


def _lacunas(eixo, mensal):
    """Faixa laranja nos meses sem cobertura completa da ANEEL."""
    for i, mes in enumerate(mensal.loc[mensal.dias_com_dados.lt(mensal.dias_no_mes), "mes"]):
        eixo.axvspan(mes, mes + pd.offsets.MonthEnd(1), color="tab:orange", alpha=0.2, lw=0,
                     label="mês sem dados completos" if i == 0 else None)


def interrupcoes_mensais(mensal):
    fig, eixos = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    for eixo, coluna, titulo, unidade in [
        (eixos[0], "interrupcoes_dia", "Interrupções não programadas da Copel", "interrupções/dia"),
        (eixos[1], "uc_horas_dia", "Consumidores × horas sem energia", "UC-horas/dia"),
    ]:
        eixo.plot(mensal.mes, mensal[coluna], marker="o", ms=3, lw=1, alpha=0.7, label="média do mês")
        if coluna == "interrupcoes_dia":
            eixo.plot(mensal.mes, mensal.media_movel_12m, lw=2.5, label="média móvel de 12 meses")
        _privatizacao(eixo, rotulo=coluna == "interrupcoes_dia")
        _lacunas(eixo, mensal)
        eixo.axvline(pd.Timestamp(INICIO_ESQUEMA_2026), color="0.4", ls=":", lw=1.2,
                     label="novo esquema ANEEL" if coluna == "interrupcoes_dia" else None)
        eixo.set(title=titulo, ylabel=unidade)
    eixos[0].legend(loc="upper left", fontsize=8)
    plt.tight_layout()
    plt.show()


def antes_depois_por_mes(mesmo_mes):
    x = np.arange(len(mesmo_mes))
    fig, eixo = plt.subplots(figsize=(11, 4.2))
    eixo.bar(x - 0.2, mesmo_mes.antes, width=0.4, color=CORES["1 antes"], label="antes (jan/22–jul/23)")
    eixo.bar(x + 0.2, mesmo_mes.depois, width=0.4, color=CORES["2 depois"], label="depois (ago/23–dez/25)")
    for xi, (_, linha) in zip(x, mesmo_mes.iterrows()):
        if pd.notna(linha.variacao):
            topo = max(linha.antes, linha.depois)
            eixo.annotate(f"{linha.variacao:+.0%}", (xi, topo), xytext=(0, 4), textcoords="offset points",
                          ha="center", fontsize=8, color="tab:red" if linha.variacao > 0 else "tab:green")
    nomes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    eixo.set_xticks(x, [nomes[m - 1] for m in mesmo_mes.mes])
    eixo.set(ylabel="interrupções/dia", title="Mesmo mês do ano: antes × depois da privatização")
    eixo.set_ylim(top=eixo.get_ylim()[1] * 1.06)
    eixo.legend(loc="lower right", fontsize=8)
    plt.show()


def carga_temperatura(faixas):
    centro = faixas.faixa_inicio + 1
    fig, eixo = plt.subplots(figsize=(8, 4))
    eixo.plot(centro, faixas.carga_relativa, marker="o", ms=7, lw=2)
    minimo = faixas.loc[faixas.carga_relativa.idxmin()]
    eixo.axvline(minimo.faixa_inicio + 1, color="tab:red", ls="--", lw=1,
                 label=f"menor carga: {minimo.faixa_inicio:.0f}–{minimo.faixa_inicio + 2:.0f} °C")
    eixo.axhline(1, color="black", lw=0.8)
    for x, v, n in zip(centro, faixas.carga_relativa, faixas.dias):
        eixo.annotate(f"n={n}", (x, v), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7, color="gray")
    eixo.set(xlabel="temperatura média dos cinco pontos (°C)", ylabel="carga máxima / média do ano",
             title="H1 · Carga do Sul por faixa de temperatura (dias úteis)")
    eixo.legend(fontsize=8)
    plt.show()
