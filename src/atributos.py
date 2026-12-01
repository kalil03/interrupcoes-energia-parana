"""Base de previsão de carga do Sul para o próximo dia civil."""

import numpy as np
import pandas as pd

from .config import PROCESSADOS

ATRASO_CARGA = 3
ATRASO_CLIMA = 6
INICIO_VALIDACAO = pd.Timestamp("2024-01-01")
INICIO_TESTE = pd.Timestamp("2025-01-01")

SEMANA = [f"dia_semana_{i}" for i in range(1, 7)]
BASICO = ["ultima_carga_rel", "semana_anterior_rel", "quatro_semanas_rel",
          "mes_seno", "mes_cosseno", *SEMANA]
FERIADOS = ["feriado_pr", "feriado_sc", "feriado_rs", "feriado_na_semana_anterior"]
CLIMA = ["temperatura", "temperatura_quadratica"]
CENARIOS = {
    "Básico": BASICO,
    "Básico + feriados": BASICO + FERIADOS,
    "Básico + clima": BASICO + CLIMA,
    "Básico + feriados + clima": BASICO + FERIADOS + CLIMA,
}


def montar_tabela(base):
    d = base.set_index("data_origem", verify_integrity=True).sort_index().asfreq("D")
    t = pd.DataFrame(index=d.index)
    t["data_alvo"] = d.index + pd.Timedelta(days=1)
    if (d.data_alvo.notna() & d.data_alvo.ne(t.data_alvo)).any():
        raise ValueError("A base de carga contém uma data-alvo diferente de D+1.")
    t["alvo"] = d.carga_max_sul_d1_mwmed

    carga = d.ons_sul_carga_max_horaria_mwmed
    recente = carga.shift(ATRASO_CARGA)
    t["nivel"] = recente.rolling(7).mean()
    t["b1_d7"] = carga.shift(6)
    t["b2_media4"] = pd.concat([carga.shift(k) for k in (6, 13, 20, 27)], axis=1).mean(
        axis=1, skipna=False
    )
    t["ultima_carga_rel"] = recente / t.nivel
    t["semana_anterior_rel"] = t.b1_d7 / t.nivel
    t["quatro_semanas_rel"] = t.b2_media4 / t.nivel

    for i in range(1, 7):
        t[f"dia_semana_{i}"] = t.data_alvo.dt.dayofweek.eq(i).astype(int)
    mes = t.data_alvo.dt.month
    t["mes_seno"] = np.sin(2 * np.pi * mes / 12)
    t["mes_cosseno"] = np.cos(2 * np.pi * mes / 12)
    for uf in ("pr", "sc", "rs"):
        t[f"feriado_{uf}"] = d[f"feriado_{uf}_d1"]
    feriado = t[FERIADOS[:3]].any(axis=1)
    t["feriado_na_semana_anterior"] = feriado.shift(7)
    t["tipo_dia"] = np.select(
        [feriado, t.data_alvo.dt.dayofweek.ge(5)],
        ["Feriado em algum estado", "Fim de semana"], default="Dia útil",
    )

    t["temperatura"] = d.clima_media_temperature_2m_mean.shift(ATRASO_CLIMA)
    t["temperatura_quadratica"] = (t.temperatura - 20) ** 2
    t = t.dropna(subset=["alvo", "nivel", *BASICO, *FERIADOS, *CLIMA]).copy()
    t[FERIADOS] = t[FERIADOS].astype(int)
    t["conjunto"] = np.select(
        [t.data_alvo < INICIO_VALIDACAO, t.data_alvo < INICIO_TESTE],
        ["treino", "validação"], default="teste",
    )
    return t


def carregar(processados=PROCESSADOS):
    return montar_tabela(pd.read_parquet(processados / "carga_sul_d1.parquet"))


def resumo_divisao(tabela):
    return tabela.groupby("conjunto", sort=False).agg(
        inicio=("data_alvo", "min"), fim=("data_alvo", "max"), dias=("alvo", "size")
    )
