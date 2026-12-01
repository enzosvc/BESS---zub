"""
Schemas Pydantic — o "contrato" da API. Todo campo em `ConfigBESSInput` e
`ConfigFinanceiraInput` corresponde 1:1 a um campo de `ConfigBESSDetalhado` /
`ConfigFinanceiraDetalhada` (ver simulation/config.py) — exceto os placeholders
calculados internamente (potencia_referencia_tust_mw, opex_fixo_capex_rs_ano),
que não fazem parte do input do usuário.
"""
from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class ConfigBESSInput(BaseModel):
    # --- dimensionamento e C-rate ---
    capacidade_nominal_mwh: float = Field(240.681, gt=0, description="Capacidade nominal do sistema, em MWh")
    c_rate: float = Field(0.25, gt=0, le=4, description="C-rate da bateria (1/C-rate = duração nominal em horas)")

    # --- janela operacional de SOC ---
    soc_inicial: float = Field(0.50, ge=0, le=1)
    soc_min: float = Field(0.0, ge=0, le=1)
    soc_max: float = Field(1.0, ge=0, le=1)

    # --- resolução temporal e prazo ---
    delta_t_h: float = Field(0.25, gt=0, description="Passo de tempo da simulação, em horas")
    dias_simulados_por_ano: int = Field(30, gt=0, le=365, description="Mês representativo, extrapolado para o ano")
    prazo_anos: int = Field(15, gt=0, le=30)

    # --- eficiência: RTE médio por ano e SOH de referência ---
    # índice 0 = comissionamento; índices 1..prazo_anos = médias de cada ano do contrato
    mean_rte_por_ano: List[float] = Field(
        default=[0.9510, 0.9448, 0.9419, 0.9396, 0.9377, 0.9359, 0.9343, 0.9329,
                  0.9322, 0.9315, 0.9309, 0.9303, 0.9297, 0.9291, 0.9286, 0.9281],
        description="RTE médio por ano (fração 0-1), índice 0 = comissionamento",
    )
    soh_referencia_por_ano: List[float] = Field(
        default=[1.0000, 1.0000, 0.9792, 0.9586, 0.9402, 0.9232, 0.9074, 0.8925,
                  0.8783, 0.8647, 0.8516, 0.8390, 0.8268, 0.8149, 0.8034, 0.7921],
        description="SOH de referência por ano (fração 0-1), índice 0 = comissionamento",
    )

    # --- temperatura ---
    temperatura_nominal_c: float = 25.0
    temperatura_media_c: float = 25.0
    temperatura_desvio_padrao_c: float = Field(6.0, ge=0)

    # --- cadeia de perdas, bateria (CC) até o POI ---
    perda_cabo_dc_ac_pct: float = Field(0.006, ge=0, le=1)
    eficiencia_pcs: float = Field(0.985, gt=0, le=1)
    eficiencia_transformador_media_pct: float = Field(0.992, gt=0, le=1)
    perda_cabo_trafo_media_alta_pct: float = Field(0.0, ge=0, le=1)
    perda_cabo_alta_tensao_pct: float = Field(0.025, ge=0, le=1)
    eficiencia_transformador_alta_pct: float = Field(0.99, gt=0, le=1)
    consumo_auxiliares_mw: float = Field(0.49448, ge=0)

    # --- disponibilidade ---
    disponibilidade_ano1_pct: float = Field(0.98, ge=0, le=1)
    disponibilidade_ano15_pct: float = Field(0.96, ge=0, le=1)
    fator_potencia_derating: float = Field(0.50, ge=0, le=1)

    # --- augmentation ---
    disponibilidade_comprometida_mwh: float = Field(
        200.0, ge=0,
        description="Piso de capacidade líquida (MWh) que dispara augmentation. "
                     "0 = nunca disparar (sem compromisso de capacidade a manter).",
    )
    margem_seguranca_augmentation: float = Field(0.05, ge=0)
    reducao_custo_modulo_aa: float = Field(0.00, ge=0, lt=1)

    # --- perfil de ordens sintéticas ---
    carga_janela1_inicio_h: float = Field(23.0, ge=0, lt=24)
    carga_janela1_fim_h: float = Field(5.0, ge=0, lt=24)
    carga_janela2_inicio_h: float = Field(10.0, ge=0, lt=24)
    carga_janela2_fim_h: float = Field(16.0, ge=0, lt=24)
    descarga_janela1_inicio_h: float = Field(5.0, ge=0, lt=24)
    descarga_janela1_fim_h: float = Field(9.0, ge=0, lt=24)
    descarga_janela2_inicio_h: float = Field(16.0, ge=0, lt=24)
    descarga_janela2_fim_h: float = Field(22.0, ge=0, lt=24)
    fracao_minima_ciclo_secundario: float = Field(0.60, ge=0, le=1)
    probabilidade_ciclo_secundario: float = Field(0.35, ge=0, le=1)

    @field_validator("mean_rte_por_ano", "soh_referencia_por_ano")
    @classmethod
    def valida_tamanho_curva(cls, v, info):
        if len(v) < 2:
            raise ValueError(f"{info.field_name} precisa ter pelo menos 2 valores (índice 0 + ano 1)")
        return v


class ConfigFinanceiraInput(BaseModel):
    capex_total_rs: float = Field(..., gt=0, description="CAPEX total do projeto, em R$")
    opex_fixo_pct_capex: float = Field(0.02, ge=0, le=1)
    opex_modo: Literal["percentual_capex", "valor_anual"] = Field(
        "percentual_capex",
        description="Como o OPEX fixo (sem TUST) é informado: % do CAPEX (opex_fixo_pct_capex) "
                    "ou valor anual em R$ (opex_fixo_rs_ano).",
    )
    opex_fixo_rs_ano: float = Field(0.0, ge=0, description="OPEX fixo anual em R$ (usado só com opex_modo='valor_anual')")
    custo_variavel_rs_mwh: float = Field(0.0, ge=0)
    preco_energia_perdas_rs_mwh: float = Field(0.0, ge=0)
    custo_augmentation_rs_mwh: float = Field(..., gt=0, description="Custo de repor 1 MWh de capacidade, R$/MWh")
    custo_nao_atendimento_rs_mwh: float = Field(400.0, ge=0)
    tarifa_tust_c_rs_kw_mes: float = Field(0.0, ge=0, description="R$/kW.mês")
    tarifa_tust_g_rs_kw_mes: float = Field(10.0, ge=0, description="R$/kW.mês")
    taxa_desconto_real: float = Field(0.10, gt=-1, description="WACC real")
    valor_residual_pct_capex: float = Field(0.00, ge=0, le=1)


class SimulacaoInput(BaseModel):
    nome: Optional[str] = Field(None, description="Nome do projeto/cenário, para salvar")
    seed: int = Field(2026, description="Semente aleatória (reprodutibilidade)")
    segmento: Literal["utility", "cei"] = Field("utility", description="Vertical de negócio do projeto")
    bess: ConfigBESSInput
    financeiro: ConfigFinanceiraInput


# =============================================================================
# Modelo de negócio: ARBITRAGEM (standalone ou FV+BESS)
# =============================================================================

class ConfigFinanceiraArbitragemInput(BaseModel):
    """Mesma família de ConfigFinanceiraInput, SEM custo_nao_atendimento_rs_mwh
    (não existe compromisso contratual a penalizar), SEM custo de augmentation
    (não existe reinvestimento nesse modelo — ver lifecycle_arbitragem.py) e
    COM `fv_acoplado`, que decide se a energia de carga é gratuita (FV) ou
    comprada no PLD (standalone)."""
    capex_total_rs: float = Field(
        ..., ge=0, description="CAPEX total do projeto, em R$ (0 = equipamento já existente, sem novo investimento)"
    )
    opex_fixo_pct_capex: float = Field(0.02, ge=0, le=1)
    opex_modo: Literal["percentual_capex", "valor_anual"] = Field(
        "percentual_capex",
        description="Como o OPEX fixo (sem TUST) é informado: % do CAPEX (opex_fixo_pct_capex) "
                    "ou valor anual em R$ (opex_fixo_rs_ano).",
    )
    opex_fixo_rs_ano: float = Field(0.0, ge=0, description="OPEX fixo anual em R$ (usado só com opex_modo='valor_anual')")
    custo_variavel_rs_mwh: float = Field(0.0, ge=0)
    preco_energia_perdas_rs_mwh: float = Field(0.0, ge=0)
    tarifa_tust_c_rs_kw_mes: float = Field(0.0, ge=0, description="R$/kW.mês")
    tarifa_tust_g_rs_kw_mes: float = Field(10.0, ge=0, description="R$/kW.mês")
    taxa_desconto_real: float = Field(0.10, gt=-1, description="WACC real")
    valor_residual_pct_capex: float = Field(0.00, ge=0, le=1)
    fv_acoplado: bool = Field(
        False,
        description="Se true, a energia de carga do BESS tem custo R$0 (energia solar própria, "
                     "presumidamente curtailed sem o BESS). Se false, o BESS compra a energia de "
                     "carga no próprio PLD (standalone).",
    )


class PrecoAnoInput(BaseModel):
    ano: int = Field(..., gt=0, description="Ano SIMULADO do projeto (1, 2, 3...), não ano calendário")
    precos_rs_mwh: List[float] = Field(
        ..., description="Preço horário (R$/MWh), múltiplo de 24h, em ordem cronológica"
    )

    @field_validator("precos_rs_mwh")
    @classmethod
    def valida_tamanho_e_faixa(cls, v):
        if len(v) == 0 or len(v) % 24 != 0:
            raise ValueError(f"precos_rs_mwh tem {len(v)} valores — precisa ser múltiplo de 24h (dias completos)")
        fora_da_faixa = [p for p in v if p < 0 or p > 100_000]
        if fora_da_faixa:
            raise ValueError(
                f"{len(fora_da_faixa)} valor(es) fora da faixa razoável (0–100.000 R$/MWh), "
                f"ex.: {fora_da_faixa[0]}. Confira a unidade/formato do arquivo."
            )
        return v


class PriceScenarioInput(BaseModel):
    name: str = Field(..., description="Nome do cenário, ex.: 'PLD SUDESTE histórico 2021-2025'")
    submercado: Optional[str] = Field(None, description="SUDESTE | SUL | NORDESTE | NORTE, se aplicável")
    fonte: Optional[str] = Field(None, description="Descrição livre da origem, ex.: 'CCEE PLD horário' ou 'EPE PDE 2035'")
    anos: List[PrecoAnoInput] = Field(..., min_length=1)

    @model_validator(mode="after")
    def valida_completude_dos_anos(self):
        """Todo ano PRECISA ter exatamente 8760 ou 8784 horas (ano completo),
        EXCETO o primeiro e o último da série — esses podem ser parciais
        (o intervalo pode começar e/ou terminar no meio de um ano-calendário,
        ex.: 'de julho/2024 até hoje'), desde que tenham pelo menos 1 dia
        completo. Um ano incompleto no MEIO da série indica erro de dado
        real (buraco), não "início/fim do intervalo" — por isso continua
        bloqueado."""
        anos_ordenados = sorted(self.anos, key=lambda a: a.ano)
        meio = anos_ordenados[1:-1] if len(anos_ordenados) > 2 else []
        for item in meio:
            n = len(item.precos_rs_mwh)
            if n not in (8760, 8784):
                raise ValueError(
                    f"Ano {item.ano} tem {n} horas — precisa ser exatamente 8760 ou 8784 "
                    f"(ano completo). Só o PRIMEIRO e o ÚLTIMO ano da série podem ser parciais."
                )
        return self


class SimulacaoArbitragemInput(BaseModel):
    nome: Optional[str] = Field(None, description="Nome do projeto/cenário, para salvar")
    seed: int = Field(2026, description="Semente aleatória (reprodutibilidade)")
    segmento: Literal["utility", "cei"] = Field("utility", description="Vertical de negócio do projeto")
    bess: ConfigBESSInput
    financeiro: ConfigFinanceiraArbitragemInput
    price_scenario_id: str = Field(..., description="ID de um cenário de preço já salvo (POST /api/price-scenarios)")

    @field_validator("bess")
    @classmethod
    def valida_bess_para_arbitragem(cls, v: ConfigBESSInput):
        if v.delta_t_h != 1.0:
            raise ValueError("Para arbitragem, delta_t_h precisa ser 1.0 (granularidade horária, igual ao PLD).")
        if v.dias_simulados_por_ano != 365:
            raise ValueError(
                "Para arbitragem, dias_simulados_por_ano precisa ser 365 — o motor roda o ano "
                "inteiro vindo do cenário de preço, sem extrapolação de um período menor."
            )
        return v


class GeracaoAnoInput(BaseModel):
    ano: int = Field(..., gt=0, description="Ano SIMULADO do projeto (1, 2, 3...), não ano calendário")
    geracao_mw: List[float] = Field(
        ..., description="Geração horária (MW), múltiplo de 24h, em ordem cronológica"
    )

    @field_validator("geracao_mw")
    @classmethod
    def valida_tamanho_e_faixa(cls, v):
        if len(v) == 0 or len(v) % 24 != 0:
            raise ValueError(f"geracao_mw tem {len(v)} valores — precisa ser múltiplo de 24h (dias completos)")
        fora_da_faixa = [p for p in v if p < 0 or p > 10_000]
        if fora_da_faixa:
            raise ValueError(
                f"{len(fora_da_faixa)} valor(es) fora da faixa razoável (0–10.000 MW), "
                f"ex.: {fora_da_faixa[0]}. Confira a unidade/formato do arquivo."
            )
        return v


class UGCScenarioInput(BaseModel):
    """UGC = Unidades de Geração e Consumo. Hoje só a curva de geração é usada
    (pelo modelo Colocalizado); `consumo` fica reservado pra uso futuro em C&I."""
    name: str = Field(..., description="Nome do UGC, ex.: 'Geração Usina Solar X 2023-2025'")
    unidade: Optional[str] = Field(None, description="Nome livre da usina/planta")
    fonte: Optional[str] = Field(None, description="Descrição livre da origem")
    anos: List[GeracaoAnoInput] = Field(..., min_length=1)

    @model_validator(mode="after")
    def valida_completude_dos_anos(self):
        """Mesma regra de price_scenarios: todo ano precisa ser completo
        (8760/8784h), exceto o primeiro e o último da série."""
        anos_ordenados = sorted(self.anos, key=lambda a: a.ano)
        meio = anos_ordenados[1:-1] if len(anos_ordenados) > 2 else []
        for item in meio:
            n = len(item.geracao_mw)
            if n not in (8760, 8784):
                raise ValueError(
                    f"Ano {item.ano} tem {n} horas — precisa ser exatamente 8760 ou 8784 "
                    f"(ano completo). Só o PRIMEIRO e o ÚLTIMO ano da série podem ser parciais."
                )
        return self


class SimulacaoColocalizadoInput(BaseModel):
    """Modelo Colocalizado: a carga da bateria é limitada pela geração REAL da
    usina (via UGC), hora a hora — não mais uma suposição de 'carga grátis nas
    horas baratas do PLD' como no Autônomo com fv_acoplado. A descarga segue a
    mesma lógica de preço do Autônomo (vende nas horas mais caras do dia)."""
    nome: Optional[str] = Field(None, description="Nome do projeto/cenário, para salvar")
    seed: int = Field(2026, description="Semente aleatória (reprodutibilidade)")
    segmento: Literal["utility", "cei"] = Field("utility", description="Vertical de negócio do projeto")
    bess: ConfigBESSInput
    financeiro: ConfigFinanceiraArbitragemInput
    price_scenario_id: str = Field(..., description="ID de um cenário de preço já salvo — usado pra decidir a descarga")
    ugc_scenario_id: str = Field(..., description="ID de um UGC já salvo — usado pra decidir a carga (geração real da usina)")

    @field_validator("bess")
    @classmethod
    def valida_bess_para_colocalizado(cls, v: ConfigBESSInput):
        if v.delta_t_h != 1.0:
            raise ValueError("Para colocalizado, delta_t_h precisa ser 1.0 (granularidade horária, igual ao PLD/UGC).")
        if v.dias_simulados_por_ano != 365:
            raise ValueError(
                "Para colocalizado, dias_simulados_por_ano precisa ser 365 — o motor roda o ano "
                "inteiro vindo dos cenários, sem extrapolação de um período menor."
            )
        return v


class SimulacaoResultado(BaseModel):
    """Espelha o dict devolvido por `engine.rodar_simulacao_completa` — ver lá
    para a estrutura exata de cada campo (mantido como dict solto/`Any` aqui
    de propósito, para não duplicar toda a modelagem de novo)."""
    entrada: dict
    perfil_ordens: dict
    trajetoria_15_anos: list
    detalhamento_custos: list
    fluxo_caixa_rs: list
    resultado_financeiro: dict


class SensibilidadeJobStatus(BaseModel):
    job_id: str
    status: str  # 'pending' | 'running' | 'completed' | 'failed'
    progresso_feito: int = 0
    progresso_total: int = 0
    resultado: Optional[list] = None
    erro: Optional[str] = None
