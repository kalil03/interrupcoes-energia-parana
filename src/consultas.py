"""Consultas da investigação no DuckDB."""

from html import escape

from IPython.display import HTML, display

CONSULTAS = {}


def consulta(nome, pergunta):
    def registrar(sql):
        CONSULTAS[nome] = (pergunta, sql.strip())
        return sql

    return registrar


consulta("mensal", "Como as interrupções não programadas evoluíram mês a mês?")("""
WITH meses AS (
    SELECT DATE_TRUNC('month', data) AS mes,
           COUNT(*) AS dias_no_mes,
           COUNT(*) FILTER (WHERE NOT sem_registro_interrupcao) AS dias_com_dados
    FROM base
    WHERE DATE_TRUNC('month', data) <= (SELECT DATE_TRUNC('month', MAX(data)) FROM dia_np)
    GROUP BY 1
),
np AS (
    SELECT DATE_TRUNC('month', data) AS mes,
           AVG(interrupcoes) AS interrupcoes_dia,
           AVG(uc_afetadas) AS uc_afetadas_dia,
           AVG(uc_horas) AS uc_horas_dia
    FROM dia_np
    GROUP BY 1
)
SELECT m.mes,
       periodo_de(m.mes) AS periodo,
       m.dias_com_dados,
       m.dias_no_mes,
       n.* EXCLUDE (mes),
       CASE WHEN COUNT(n.interrupcoes_dia) FILTER (WHERE m.dias_com_dados = m.dias_no_mes) OVER janela = 12
            THEN AVG(n.interrupcoes_dia) OVER janela END AS media_movel_12m
FROM meses m
LEFT JOIN np n USING (mes)
WINDOW janela AS (PARTITION BY m.mes >= DATE '2026-01-01'
                  ORDER BY m.mes ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
ORDER BY m.mes
""")


consulta("mesmo_mes", "Comparando o mesmo mês do ano, depois da privatização há mais interrupções?")("""
WITH por_mes AS (
    SELECT mes,
           COUNT(*) FILTER (WHERE periodo = '1 antes') AS dias_antes,
           COUNT(*) FILTER (WHERE periodo = '2 depois') AS dias_depois,
           AVG(interrupcoes) FILTER (WHERE periodo = '1 antes') AS antes,
           AVG(interrupcoes) FILTER (WHERE periodo = '2 depois') AS depois,
           AVG(chuva_max) FILTER (WHERE periodo = '1 antes') AS chuva_antes,
           AVG(chuva_max) FILTER (WHERE periodo = '2 depois') AS chuva_depois
    FROM dia_np
    GROUP BY mes
)
SELECT *, depois / antes - 1 AS variacao
FROM por_mes
ORDER BY mes
""")


consulta("clima_periodo", "Em dias de chuva ou vento forte, a Copel passou a ter mais ou menos interrupções?")("""
WITH limiares AS (
    -- dia extremo: chuva ou rajada acima do percentil 95 do período todo
    SELECT quantile_cont(chuva_max, 0.95) AS p95_chuva,
           quantile_cont(rajada_max, 0.95) AS p95_rajada
    FROM dia_np
    WHERE chuva_max IS NOT NULL AND rajada_max IS NOT NULL
      AND data < DATE '2026-01-01'
),
dias AS (
    SELECT d.*, (d.chuva_max >= l.p95_chuva OR d.rajada_max >= l.p95_rajada) AS extremo
    FROM dia_np d, limiares l
    WHERE d.chuva_max IS NOT NULL AND d.rajada_max IS NOT NULL
      AND d.data < DATE '2026-01-01'
)
SELECT periodo,
       COUNT(*) FILTER (WHERE extremo) AS dias_extremos,
       COUNT(*) FILTER (WHERE NOT extremo) AS dias_normais,
       AVG(interrupcoes) FILTER (WHERE extremo) AS media_dia_extremo,
       AVG(interrupcoes) FILTER (WHERE NOT extremo) AS media_dia_normal,
       media_dia_extremo / media_dia_normal AS razao
FROM dias
GROUP BY periodo
ORDER BY periodo
""")

consulta("recorrencia", "Quando um conjunto falha, quanto tempo leva para falhar de novo?")("""
WITH cobertura AS (
    -- contador de dias sem dados da ANEEL, para descartar intervalos que atravessam lacunas
    SELECT data, SUM(CAST(sem_registro_interrupcao AS INT)) OVER (ORDER BY data) AS lacunas
    FROM base
),
falhas AS (
    SELECT c.conjunto, c.data, k.lacunas, periodo_de(c.data) AS periodo
    FROM conjunto_dia c
    JOIN cobertura k USING (data)
    WHERE c.interrupcoes_nao_programadas > 0
),
intervalos AS (
    SELECT conjunto, data, periodo,
           date_diff('day', LAG(data) OVER w, data) AS dias_desde_anterior,
           lacunas - LAG(lacunas) OVER w AS lacunas_no_intervalo
    FROM falhas
    WINDOW w AS (PARTITION BY conjunto, periodo ORDER BY data)
)
SELECT periodo,
       COUNT(*) AS intervalos,
       AVG(CAST(dias_desde_anterior = 1 AS DOUBLE)) AS frac_no_dia_seguinte,
       AVG(CAST(dias_desde_anterior <= 7 AS DOUBLE)) AS frac_em_ate_7_dias,
       MEDIAN(dias_desde_anterior) AS mediana_dias,
       AVG(dias_desde_anterior) AS media_dias
FROM intervalos
WHERE dias_desde_anterior IS NOT NULL AND lacunas_no_intervalo = 0
GROUP BY 1
ORDER BY 1
""")

consulta("carga_temperatura", "A carga máxima do Sul muda com a temperatura? (dias úteis)")("""
WITH uteis AS (
    SELECT temp_media,
           -- carga dividida pela média do ano, para o crescimento anual não atrapalhar
           carga_max / AVG(carga_max) OVER (PARTITION BY YEAR(data)) AS carga_relativa
    FROM carga_desenvolvimento
    WHERE n_ufs_feriado = 0 AND dia_semana < 5 AND temp_media IS NOT NULL
)
SELECT FLOOR(temp_media / 2) * 2 AS faixa_inicio,
       COUNT(*) AS dias,
       AVG(carga_relativa) AS carga_relativa
FROM uteis
GROUP BY 1
HAVING COUNT(*) >= 10
ORDER BY 1
""")

consulta("feriados", "Quanto a carga cai num feriado em relação aos dias úteis parecidos?")("""
WITH feriados AS (
    SELECT data, carga_max, n_ufs_feriado,
           COALESCE(feriado_nome, 'feriado estadual SC/RS') AS feriado
    FROM carga_desenvolvimento
    WHERE n_ufs_feriado > 0 AND dia_semana < 5
),
referencias AS (
    -- mesmo dia da semana 7 e 14 dias antes e depois, sem feriado
    SELECT f.data, AVG(r.carga_max) AS carga_referencia, COUNT(*) AS n_referencias
    FROM feriados f
    JOIN carga_desenvolvimento r ON r.n_ufs_feriado = 0 AND ABS(date_diff('day', f.data, r.data)) IN (7, 14)
    GROUP BY f.data
)
SELECT f.data, f.feriado, f.n_ufs_feriado, f.carga_max, r.carga_referencia,
       f.carga_max / r.carga_referencia - 1 AS variacao
FROM feriados f
JOIN referencias r USING (data)
WHERE r.n_referencias >= 2
ORDER BY variacao
""")


def rodar(con, nome, mostrar_sql=True):
    """Mostra a pergunta e o SQL, executa e devolve o resultado como DataFrame."""
    pergunta, sql = CONSULTAS[nome]
    if mostrar_sql:
        display(HTML(f"<details><summary>Ver SQL · {escape(pergunta)}</summary><pre>{escape(sql)}</pre></details>"))
    return con.sql(sql).df()


def tabela_antes_depois(dias, recorrencia):
    grupos = dias.groupby("periodo")
    medias = grupos[["interrupcoes", "uc_afetadas"]].mean()
    taxas = recorrencia.set_index("periodo")["frac_no_dia_seguinte"]
    tabela = medias.join(taxas).loc[["1 antes", "2 depois"]].T
    tabela.columns = ["Antes", "Depois"]
    recorrencia_dia = "Intervalos com nova interrupção no dia seguinte no mesmo conjunto"
    tabela.index = [
        "Interrupções não programadas por dia",
        "Unidades consumidoras afetadas por dia (soma por interrupção)",
        recorrencia_dia,
    ]
    diferenca = tabela["Depois"] - tabela["Antes"]
    tabela["Variação"] = diferenca / tabela["Antes"]
    tabela.loc[recorrencia_dia, "Variação"] = 100 * diferenca.loc[recorrencia_dia]

    cobertura = grupos.size()
    legenda = f"A Copel teve registros em {cobertura['1 antes']} dias antes e {cobertura['2 depois']} dias depois."
    return (tabela.style
            .format({"Antes": "{:,.0f}", "Depois": "{:,.0f}", "Variação": "{:+.1%}"}, decimal=",", thousands=".")
            .format("{:.2%}", subset=([recorrencia_dia], ["Antes", "Depois"]), decimal=",")
            .format(lambda v: f"{v:+.2f}".replace(".", ",") + " p.p.", subset=([recorrencia_dia], ["Variação"]))
            .set_caption(legenda))
