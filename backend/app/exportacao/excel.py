"""
Exporta o resultado de uma simulação para um modelo financeiro em .xlsx com
fórmulas, para o usuário testar sensibilidades no Excel.

Modelo híbrido: a física (despacho, degradação, perdas, capacidade) vem da
simulação como VALORES anuais — ela não cabe em fórmulas de planilha. Toda a
camada financeira (OPEX, TUST, custos, fluxo de caixa, VPL, TIR, BID de
equilíbrio e sensibilidades) é FÓRMULA sobre esses valores e sobre as
premissas editáveis. Com as premissas originais, a planilha reproduz os
números da plataforma (a aba Resultados mostra a diferença).

As fórmulas espelham simulation/financial.py (LRCAP) e
simulation/financial_arbitragem.py (Autônomo/Colocalizado/C&I); qualquer
mudança na regra financeira precisa ser replicada aqui.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

# ---------------------------------------------------------------------------
# estilos
# ---------------------------------------------------------------------------
AMARELO = PatternFill('solid', fgColor='FFF2CC')   # premissa editável
CINZA = PatternFill('solid', fgColor='EDEDED')     # valor da simulação (não recalcula)
AZUL = PatternFill('solid', fgColor='12183C')      # cabeçalho
TITULO = Font(bold=True, size=14)
CABECALHO = Font(bold=True, color='FFFFFF')
NEGRITO = Font(bold=True)
NOTA = Font(italic=True, color='6A73A0', size=9)
BORDA = Border(bottom=Side(style='thin', color='BFBFBF'))

FMT_RS = '"R$" #,##0;[Red]-"R$" #,##0'
FMT_PCT = '0.00%'
FMT_MWH = '#,##0.0'
FMT_NUM = '#,##0.0000'
FMT_X = '0.00"x"'

OPEX_PCT_TEXTO = '% do CAPEX'
OPEX_ANUAL_TEXTO = 'R$/ano'

ROTULO_MODELO = {
    'lrcap': 'LRCAP',
    'arbitragem_standalone': 'Autônomo / Arbitragem standalone',
    'arbitragem_fv_bess': 'Arbitragem FV + BESS',
    'colocalizado': 'Colocalizado',
}


def _nomear(wb: Workbook, nome: str, aba: str, celula: str) -> None:
    """Nome definido (ex.: CAPEX) para deixar as fórmulas legíveis."""
    col, lin = ''.join(c for c in celula if c.isalpha()), ''.join(c for c in celula if c.isdigit())
    wb.defined_names[nome] = DefinedName(nome, attr_text=f"'{aba}'!${col}${lin}")


def _cabecalho(ws, linha: int, titulos: list[str]) -> None:
    for i, t in enumerate(titulos, start=1):
        c = ws.cell(row=linha, column=i, value=t)
        c.font, c.fill = CABECALHO, AZUL
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[linha].height = 32


def _larguras(ws, larguras: list[int]) -> None:
    for i, w in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ---------------------------------------------------------------------------
# aba Premissas
# ---------------------------------------------------------------------------
def _aba_premissas(wb: Workbook, resultado: dict, nome_projeto: str, business_model: str, lrcap: bool) -> None:
    ws = wb.active
    ws.title = 'Premissas'
    cfg, fin = resultado['entrada']['cfg'], resultado['entrada']['fin']
    traj = resultado['trajetoria_15_anos']

    ws['A1'] = f'Modelo financeiro — {nome_projeto}'
    ws['A1'].font = TITULO
    ws['A2'] = (f"{ROTULO_MODELO.get(business_model, business_model)} · gerado pelo BESS ZUB em "
                f"{datetime.now(timezone.utc):%d/%m/%Y} · versão do modelo {resultado.get('versao_modelo', '—')}")
    ws['A2'].font = NOTA
    ws['A3'] = ('Amarelo = premissa editável · Cinza = valor da simulação (não recalcula: para mudar a física, '
                'simule de novo na plataforma) · Branco = fórmula.')
    ws['A3'].font = NOTA

    _cabecalho(ws, 5, ['Premissa', 'Valor', 'Unidade', 'Observação'])
    opex_anual = fin.get('opex_modo', 'percentual_capex') == 'valor_anual'

    linhas: list[tuple] = [
        # (nome definido, rótulo, valor, formato, unidade, observação, editável)
        ('CAPEX', 'CAPEX total', fin['capex_total_rs'], FMT_RS, 'R$', '', True),
        ('OPEX_MODO', 'OPEX fixo informado em', OPEX_ANUAL_TEXTO if opex_anual else OPEX_PCT_TEXTO, None, '',
         f'"{OPEX_PCT_TEXTO}" ou "{OPEX_ANUAL_TEXTO}" (lista)', True),
        ('OPEX_PCT', 'OPEX fixo (% do CAPEX)', fin['opex_fixo_pct_capex'], FMT_PCT, '% CAPEX/ano',
         f'usado com "{OPEX_PCT_TEXTO}"', True),
        ('OPEX_ANUAL', 'OPEX fixo anual', fin.get('opex_fixo_rs_ano', 0.0), FMT_RS, 'R$/ano',
         f'usado com "{OPEX_ANUAL_TEXTO}"', True),
        ('CUSTO_VAR', 'Custo variável', fin['custo_variavel_rs_mwh'], FMT_RS, 'R$/MWh',
         'sobre a energia entregue' if lrcap else 'sobre a energia vendida', True),
        ('PRECO_PERDAS', 'Preço da energia de perdas', fin['preco_energia_perdas_rs_mwh'], FMT_RS, 'R$/MWh', '', True),
        ('TUST_C', 'Tarifa TUST-C', fin['tarifa_tust_c_rs_kw_mes'], '#,##0.00', 'R$/kW.mês', '', True),
        ('TUST_G', 'Tarifa TUST-G', fin['tarifa_tust_g_rs_kw_mes'], '#,##0.00', 'R$/kW.mês', '', True),
        ('WACC', 'WACC (taxa de desconto real)', fin['taxa_desconto_real'], FMT_PCT, '% a.a.', '', True),
        ('RESIDUAL_PCT', 'Valor residual', fin['valor_residual_pct_capex'], FMT_PCT, '% do CAPEX',
         '× SOH final, no último ano', True),
    ]
    if lrcap:
        linhas += [
            ('BID_INFORMADO', 'BID contratado (opcional)', None, FMT_RS, 'R$/ano',
             'em branco = usa o BID de equilíbrio (aba Resultados)', True),
            ('PENALIDADE', 'Penalidade de não atendimento', fin['custo_nao_atendimento_rs_mwh'], FMT_RS, 'R$/MWh',
             'sobre o déficit de descarga', True),
            ('CUSTO_AUG', 'Custo de augmentation (ano 1)', fin['custo_augmentation_rs_mwh'], FMT_RS, 'R$/MWh', '', True),
            ('REDUCAO_AUG', 'Redução do custo do módulo', cfg['reducao_custo_modulo_aa'], FMT_PCT, '% a.a.', '', True),
        ]
    else:
        linhas += [
            ('MULT_PRECO', 'Multiplicador do preço (PLD)', 1.0, FMT_X, '×',
             'escala compra e venda; exato, pois o despacho não muda com um fator único', True),
        ]
    linhas += [
        ('C_RATE', 'C-rate', cfg['c_rate'], '0.00', '1/h', 'da simulação (base da TUST)', False),
        ('CAPACIDADE', 'Capacidade nominal', cfg['capacidade_nominal_mwh'], FMT_MWH, 'MWh', 'da simulação', False),
        ('N_ANOS', 'Horizonte da análise', len(traj), '0', 'anos', 'anos simulados', False),
    ]

    for i, (nome, rotulo, valor, fmt, unidade, obs, editavel) in enumerate(linhas, start=6):
        ws.cell(row=i, column=1, value=rotulo)
        c = ws.cell(row=i, column=2, value=valor)
        c.fill = AMARELO if editavel else CINZA
        if fmt:
            c.number_format = fmt
        ws.cell(row=i, column=3, value=unidade)
        ws.cell(row=i, column=4, value=obs).font = NOTA
        for col in range(1, 5):
            ws.cell(row=i, column=col).border = BORDA
        _nomear(wb, nome, 'Premissas', f'B{i}')
        if nome == 'OPEX_MODO':
            dv = DataValidation(type='list', formula1=f'"{OPEX_PCT_TEXTO},{OPEX_ANUAL_TEXTO}"', allow_blank=False)
            ws.add_data_validation(dv)
            dv.add(c)

    _larguras(ws, [34, 20, 14, 62])
    ws.freeze_panes = 'A6'


# ---------------------------------------------------------------------------
# aba Física anual (valores)
# ---------------------------------------------------------------------------
COLUNAS_FISICA_LRCAP = [
    ('ano', 'Ano', '0'),
    ('soh_fim_ano', 'SOH no fim do ano', FMT_PCT),
    ('capacidade_liquida_poi_mwh', 'Capacidade líquida no POI (MWh)', FMT_MWH),
    ('energia_liquida_poi_mwh_ano', 'Energia entregue no POI (MWh)', FMT_MWH),
    ('perdas_mwh_ano', 'Perdas (MWh)', FMT_MWH),
    ('deficit_descarga_mwh_ano', 'Déficit de descarga (MWh)', FMT_MWH),
    ('incremento_augmentation_mwh', 'Augmentation (MWh adicionados)', FMT_MWH),
]
COLUNAS_FISICA_PRECO = [
    ('ano', 'Ano', '0'),
    ('soh_fim_ano', 'SOH no fim do ano', FMT_PCT),
    ('capacidade_liquida_poi_mwh', 'Capacidade líquida no POI (MWh)', FMT_MWH),
    ('energia_vendida_mwh_ano', 'Energia vendida (MWh)', FMT_MWH),
    ('energia_comprada_mwh_ano', 'Energia comprada/carregada (MWh)', FMT_MWH),
    ('perdas_mwh_ano', 'Perdas (MWh)', FMT_MWH),
    ('receita_venda_rs_ano', 'Receita de venda no PLD base (R$)', FMT_RS),
    ('custo_compra_rs_ano', 'Custo de compra no PLD base (R$)', FMT_RS),
]
LINHA_1_FISICA = 6  # ano 1 da física fica na linha 6; o ano t, na linha 5 + t


def _aba_fisica(wb: Workbook, resultado: dict, lrcap: bool) -> dict[str, str]:
    """Escreve os valores anuais e devolve, por chave, a letra da coluna."""
    ws = wb.create_sheet('Física anual')
    colunas = COLUNAS_FISICA_LRCAP if lrcap else COLUNAS_FISICA_PRECO
    ws['A1'] = 'Física anual — valores da simulação (não recalculam)'
    ws['A1'].font = TITULO
    ws['A2'] = ('Despacho, degradação, perdas e capacidade vêm do motor da plataforma. Para mudar capacidade, '
                'C-rate, RTE/SOH, perdas ou disponibilidade, simule de novo e exporte outra vez.')
    ws['A2'].font = NOTA
    _cabecalho(ws, 5, [titulo for _, titulo, _ in colunas])
    letras = {chave: get_column_letter(i) for i, (chave, _, _) in enumerate(colunas, start=1)}
    for t, linha in enumerate(resultado['trajetoria_15_anos'], start=1):
        for i, (chave, _, fmt) in enumerate(colunas, start=1):
            c = ws.cell(row=LINHA_1_FISICA - 1 + t, column=i, value=linha.get(chave) or 0)
            c.number_format = fmt
            if i > 1:
                c.fill = CINZA
    _larguras(ws, [8] + [20] * (len(colunas) - 1))
    ws.freeze_panes = 'B6'
    return letras


# ---------------------------------------------------------------------------
# aba Fluxo de caixa (fórmulas)
# ---------------------------------------------------------------------------
LINHA_ANO_0 = 6  # ano 0 na linha 6; o ano t, na linha 6 + t


def _aba_fluxo(wb: Workbook, n: int, fis: dict[str, str], lrcap: bool) -> dict[str, str]:
    ws = wb.create_sheet('Fluxo de caixa')
    ws['A1'] = 'Fluxo de caixa — fórmulas sobre Premissas e Física anual'
    ws['A1'].font = TITULO
    F = "'Física anual'!"
    ult_fis = LINHA_1_FISICA - 1 + n
    cap_max = f"MAX({F}${fis['capacidade_liquida_poi_mwh']}${LINHA_1_FISICA}:${fis['capacidade_liquida_poi_mwh']}${ult_fis})"

    # (chave, título, fórmula do ano t>=1 com {r}=linha do fluxo e {f}=linha da física)
    if lrcap:
        colunas = [
            ('receita', 'Receita (BID)', 'BID_USADO'),
            ('opex_fixo', 'OPEX fixo', f'IF(OPEX_MODO="{OPEX_ANUAL_TEXTO}",OPEX_ANUAL,OPEX_PCT*CAPEX)'),
            ('tust', 'TUST (C+G)', f'{cap_max}*C_RATE*1000*(TUST_C+TUST_G)*12'),
            ('custo_var', 'Custo variável', f"{F}{fis['energia_liquida_poi_mwh_ano']}{{f}}*CUSTO_VAR"),
            ('custo_perdas', 'Custo das perdas', f"{F}{fis['perdas_mwh_ano']}{{f}}*PRECO_PERDAS"),
            ('penalidade', 'Penalidade', f"{F}{fis['deficit_descarga_mwh_ano']}{{f}}*PENALIDADE"),
            ('augmentation', 'Augmentation',
             f"{F}{fis['incremento_augmentation_mwh']}{{f}}*CUSTO_AUG*(1-REDUCAO_AUG)^(A{{r}}-1)"),
        ]
        custos = ['opex_fixo', 'tust', 'custo_var', 'custo_perdas', 'penalidade', 'augmentation']
    else:
        colunas = [
            ('venda', 'Receita de venda', f"{F}{fis['receita_venda_rs_ano']}{{f}}*MULT_PRECO"),
            ('compra', 'Custo de compra', f"{F}{fis['custo_compra_rs_ano']}{{f}}*MULT_PRECO"),
            ('receita', 'Receita líquida', '{venda}{r}-{compra}{r}'),
            ('opex_fixo', 'OPEX fixo', f'IF(OPEX_MODO="{OPEX_ANUAL_TEXTO}",OPEX_ANUAL,OPEX_PCT*CAPEX)'),
            ('tust', 'TUST (C+G)', f'{cap_max}*C_RATE*1000*(TUST_C+TUST_G)*12'),
            ('custo_var', 'Custo variável', f"{F}{fis['energia_vendida_mwh_ano']}{{f}}*CUSTO_VAR"),
            ('custo_perdas', 'Custo das perdas', f"{F}{fis['perdas_mwh_ano']}{{f}}*PRECO_PERDAS"),
        ]
        custos = ['opex_fixo', 'tust', 'custo_var', 'custo_perdas']

    chaves = ['ano', 'fd'] + [c[0] for c in colunas] + ['custos_sem_opex', 'custo_total', 'residual', 'fluxo', 'descontado']
    letra = {k: get_column_letter(i) for i, k in enumerate(chaves, start=1)}
    titulos = (['Ano', 'Fator de desconto'] + [c[1] for c in colunas]
               + ['Custos exceto OPEX fixo', 'Custo operacional total', 'Valor residual', 'Fluxo de caixa',
                  'Fluxo descontado'])
    _cabecalho(ws, 5, titulos)

    ult = LINHA_ANO_0 + n
    for t in range(0, n + 1):
        r = LINHA_ANO_0 + t
        f = LINHA_1_FISICA - 1 + t
        ws.cell(row=r, column=1, value=t)
        ws[f"{letra['fd']}{r}"] = f'=1/(1+WACC)^A{r}'
        ws[f"{letra['fd']}{r}"].number_format = '0.0000'
        if t == 0:
            ws[f"{letra['fluxo']}{r}"] = '=-CAPEX'
        else:
            for chave, _, formula in colunas:
                ws[f'{letra[chave]}{r}'] = '=' + formula.format(r=r, f=f, **letra)
            sem_opex = '+'.join(f'{letra[k]}{r}' for k in custos if k != 'opex_fixo')
            ws[f"{letra['custos_sem_opex']}{r}"] = f'={sem_opex}'
            ws[f"{letra['custo_total']}{r}"] = f"={letra['opex_fixo']}{r}+{letra['custos_sem_opex']}{r}"
            residual = (f"=RESIDUAL_PCT*CAPEX*{F}{fis['soh_fim_ano']}{f}" if t == n else '=0')
            ws[f"{letra['residual']}{r}"] = residual
            ws[f"{letra['fluxo']}{r}"] = (f"={letra['receita']}{r}-{letra['custo_total']}{r}+{letra['residual']}{r}")
        ws[f"{letra['descontado']}{r}"] = f"={letra['fluxo']}{r}*{letra['fd']}{r}"
        for k in chaves[2:]:
            ws[f'{letra[k]}{r}'].number_format = FMT_RS

    # totais (valores descontados) e nomes usados por Resultados/Sensibilidades
    rt = ult + 2
    ws.cell(row=rt, column=1, value='Valor presente (anos 1..N)').font = NEGRITO
    fd = f"${letra['fd']}${LINHA_ANO_0 + 1}:${letra['fd']}${ult}"
    for k in chaves[2:-1]:
        ws[f'{letra[k]}{rt}'] = f"=SUMPRODUCT({letra[k]}{LINHA_ANO_0 + 1}:{letra[k]}{ult},{fd})"
        ws[f'{letra[k]}{rt}'].number_format = FMT_RS
        ws[f'{letra[k]}{rt}'].font = NEGRITO
    ws[f"{letra['descontado']}{rt}"] = f"=SUM({letra['descontado']}{LINHA_ANO_0}:{letra['descontado']}{ult})"
    ws[f"{letra['descontado']}{rt}"].number_format = FMT_RS
    ws[f"{letra['descontado']}{rt}"].font = NEGRITO

    faixa = lambda k, ini=LINHA_ANO_0 + 1: f"'Fluxo de caixa'!${letra[k]}${ini}:${letra[k]}${ult}"  # noqa: E731
    wb.defined_names['FLUXO_ANOS'] = DefinedName('FLUXO_ANOS', attr_text=faixa('fluxo'))
    wb.defined_names['FLUXO_TODOS'] = DefinedName('FLUXO_TODOS', attr_text=faixa('fluxo', LINHA_ANO_0))
    wb.defined_names['RECEITA_ANOS'] = DefinedName('RECEITA_ANOS', attr_text=faixa('receita'))
    wb.defined_names['CUSTOS_SEM_OPEX'] = DefinedName('CUSTOS_SEM_OPEX', attr_text=faixa('custos_sem_opex'))
    wb.defined_names['CUSTO_TOTAL'] = DefinedName('CUSTO_TOTAL', attr_text=faixa('custo_total'))
    wb.defined_names['FD_ANOS'] = DefinedName('FD_ANOS', attr_text=faixa('fd'))
    for nome, k in [('VP_RECEITA', 'receita'), ('VP_OPEX_FIXO', 'opex_fixo'), ('VP_TUST', 'tust'),
                    ('VP_CUSTOS_SEM_OPEX', 'custos_sem_opex'), ('VP_CUSTO_TOTAL', 'custo_total'),
                    ('VP_RESIDUAL', 'residual')] + ([('VP_PENALIDADE', 'penalidade'), ('VP_AUG', 'augmentation')]
                                                    if lrcap else []):
        _nomear(wb, nome, 'Fluxo de caixa', f'{letra[k]}{rt}')
    _nomear(wb, 'VALOR_RESIDUAL', 'Fluxo de caixa', f"{letra['residual']}{ult}")

    _larguras(ws, [8, 11] + [17] * (len(chaves) - 2))
    ws.freeze_panes = 'C6'
    return letra


# ---------------------------------------------------------------------------
# aba Resultados
# ---------------------------------------------------------------------------
ANUIDADE = 'IF({r}=0,N_ANOS,(1-(1+{r})^-N_ANOS)/{r})'  # soma dos fatores de desconto dos anos 1..N


def _aba_resultados(wb: Workbook, resultado: dict, fluxo: dict[str, str], lrcap: bool) -> None:
    ws = wb.create_sheet('Resultados')
    rf = resultado['resultado_financeiro']
    ws['A1'] = 'Resultados'
    ws['A1'].font = TITULO
    ws['A2'] = ('"Na plataforma" = valor da simulação exportada. Com as premissas originais, a diferença é ~0; '
                'ao editar premissas, a planilha passa a divergir de propósito.')
    ws['A2'].font = NOTA
    _cabecalho(ws, 4, ['Indicador', 'Planilha', 'Na plataforma', 'Diferença'])

    linhas: list[tuple] = []
    if lrcap:
        linhas += [
            ('BID_EQUILIBRIO', 'BID de equilíbrio (VPL = 0)',
             f'=(CAPEX+VP_CUSTO_TOTAL-VALOR_RESIDUAL/(1+WACC)^N_ANOS)/{ANUIDADE.format(r="WACC")}',
             rf['bid_equilibrio_rs_ano'], FMT_RS),
            ('BID_USADO', 'BID usado no fluxo', '=IF(ISBLANK(BID_INFORMADO),BID_EQUILIBRIO,BID_INFORMADO)', None, FMT_RS),
        ]
        vpl_plataforma = rf['vpl_no_bid_equilibrio_rs']
    else:
        vpl_plataforma = rf['vpl_rs']
    linhas += [
        ('VPL', 'VPL', '=INDEX(FLUXO_TODOS,1)+NPV(WACC,FLUXO_ANOS)', vpl_plataforma, FMT_RS),
        ('TIR', 'TIR', '=IFERROR(IRR(FLUXO_TODOS),"não converge")',
         None if rf['tir_pct_aa'] is None else rf['tir_pct_aa'] / 100, FMT_PCT),
        (None, 'WACC', '=WACC', rf['wacc_pct_aa'] / 100, FMT_PCT),
        (None, 'OPEX fixo + TUST (ano 1)',
         f"='Fluxo de caixa'!{fluxo['opex_fixo']}{LINHA_ANO_0 + 1}+'Fluxo de caixa'!{fluxo['tust']}{LINHA_ANO_0 + 1}",
         rf['opex_fixo_capex_rs_ano'], FMT_RS),
    ]
    if not lrcap:
        linhas += [
            (None, 'Receita líquida média/ano', '=AVERAGE(RECEITA_ANOS)', rf['receita_liquida_media_rs_ano'], FMT_RS),
            (None, 'Receita líquida — ano 1', '=INDEX(RECEITA_ANOS,1)', rf['receita_liquida_ano1_rs'], FMT_RS),
        ]

    for i, (nome, rotulo, formula, plataforma, fmt) in enumerate(linhas, start=5):
        ws.cell(row=i, column=1, value=rotulo).font = NEGRITO
        ws.cell(row=i, column=2, value=formula).number_format = fmt
        if plataforma is not None:
            ws.cell(row=i, column=3, value=plataforma).number_format = fmt
            ws.cell(row=i, column=3).fill = CINZA
            ws.cell(row=i, column=4, value=f'=IFERROR(B{i}-C{i},"—")').number_format = fmt
        if nome:
            _nomear(wb, nome, 'Resultados', f'B{i}')
    _larguras(ws, [32, 20, 20, 16])


# ---------------------------------------------------------------------------
# aba Sensibilidades (tornado + grade WACC × CAPEX), tudo em fórmula
# ---------------------------------------------------------------------------
def _aba_sensibilidades(wb: Workbook, lrcap: bool) -> None:
    ws = wb.create_sheet('Sensibilidades')
    metrica = 'BID de equilíbrio' if lrcap else 'VPL'
    ws['A1'] = f'Sensibilidades — {metrica}'
    ws['A1'].font = TITULO
    ws['A2'] = ('Cada linha varia UMA premissa e mantém as outras como na aba Premissas. A física fica fixa '
                '(valores da simulação). Edite as células amarelas.')
    ws['A2'].font = NOTA

    ws['A4'] = 'Variação do tornado (±)'
    ws['B4'] = 0.20
    ws['B4'].number_format = '0%'
    ws['B4'].fill = AMARELO
    _nomear(wb, 'VAR', 'Sensibilidades', 'B4')

    # Métrica em função de multiplicadores (kc = CAPEX, ko = OPEX fixo, kt = TUST, kx = 4º fator) e taxa r.
    # O OPEX fixo só escala com o CAPEX no modo "% do CAPEX".
    opex = f'IF(OPEX_MODO="{OPEX_ANUAL_TEXTO}",1,{{kc}})*{{ko}}*VP_OPEX_FIXO'
    if lrcap:
        # BID = (CAPEX + VP custos − VP residual) / Σ fatores de desconto; custos lineares nos multiplicadores
        def metrica_k(kc='1', ko='1', kt='1', kp='1', ka='1'):
            return (f'=({kc}*CAPEX+{opex.format(kc=kc, ko=ko)}+{kt}*VP_TUST+{kp}*VP_PENALIDADE+{ka}*VP_AUG'
                    f'+(VP_CUSTOS_SEM_OPEX-VP_TUST-VP_PENALIDADE-VP_AUG)-{kc}*VP_RESIDUAL)/SUM(FD_ANOS)')

        def metrica_r(r):
            return (f'=(CAPEX+NPV({r},CUSTO_TOTAL)-VALOR_RESIDUAL/(1+{r})^N_ANOS)/{ANUIDADE.format(r=r)}')
        fatores = [('CAPEX', dict(kc='{k}')), ('OPEX fixo', dict(ko='{k}')), ('TUST', dict(kt='{k}')),
                   ('Penalidade de não atendimento', dict(kp='{k}')), ('Custo de augmentation', dict(ka='{k}'))]
    else:
        # VPL = −CAPEX + VP receita − VP custos + VP residual
        def metrica_k(kc='1', ko='1', kt='1', kp='1'):
            return (f'=-{kc}*CAPEX+{kp}*VP_RECEITA-{opex.format(kc=kc, ko=ko)}-{kt}*VP_TUST'
                    f'-(VP_CUSTOS_SEM_OPEX-VP_TUST)+{kc}*VP_RESIDUAL')

        def metrica_r(r):
            return f'=-CAPEX+NPV({r},FLUXO_ANOS)'
        fatores = [('CAPEX', dict(kc='{k}')), ('OPEX fixo', dict(ko='{k}')), ('TUST', dict(kt='{k}')),
                   ('Preço do PLD (compra e venda)', dict(kp='{k}'))]

    _cabecalho(ws, 6, ['Premissa', 'Fator −', 'Fator +', f'{metrica} (−)', f'{metrica} (+)', 'Amplitude'])
    linha = 7
    for rotulo, k in fatores:
        ws.cell(row=linha, column=1, value=rotulo)
        ws[f'B{linha}'] = '=1-VAR'
        ws[f'C{linha}'] = '=1+VAR'
        ws[f'D{linha}'] = metrica_k(**{a: v.format(k=f'B{linha}') for a, v in k.items()})
        ws[f'E{linha}'] = metrica_k(**{a: v.format(k=f'C{linha}') for a, v in k.items()})
        linha += 1
    ws.cell(row=linha, column=1, value='WACC')
    ws[f'B{linha}'] = '=WACC*(1-VAR)'
    ws[f'C{linha}'] = '=WACC*(1+VAR)'
    ws[f'D{linha}'] = metrica_r(f'B{linha}')
    ws[f'E{linha}'] = metrica_r(f'C{linha}')
    for r in range(7, linha + 1):
        ws[f'F{r}'] = f'=ABS(E{r}-D{r})'
        for col in 'DEF':
            ws[f'{col}{r}'].number_format = FMT_RS
        for col in 'BC':
            ws[f'{col}{r}'].number_format = FMT_PCT if r == linha else '0%'
    ws.cell(row=linha + 1, column=1, value='Base (premissas atuais)').font = NEGRITO
    ws[f'D{linha + 1}'] = metrica_k()
    ws[f'D{linha + 1}'].number_format = FMT_RS
    ws[f'D{linha + 1}'].font = NEGRITO

    # grade WACC × CAPEX
    g = linha + 4
    ws.cell(row=g - 1, column=1, value=f'{metrica}: WACC (linhas) × multiplicador do CAPEX (colunas)').font = NEGRITO
    multiplicadores = [0.8, 0.9, 1.0, 1.1, 1.2]
    deslocamentos = [-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03]
    ws.cell(row=g, column=1, value='WACC \\ CAPEX').font = CABECALHO
    ws.cell(row=g, column=1).fill = AZUL
    for j, m in enumerate(multiplicadores, start=2):
        c = ws.cell(row=g, column=j, value=m)
        c.number_format, c.fill = '0%', AMARELO
    for i, d in enumerate(deslocamentos, start=g + 1):
        c = ws.cell(row=i, column=1, value=f'=MAX(WACC+({d}),0.0001)')
        c.number_format, c.fill = FMT_PCT, AMARELO
        for j in range(2, len(multiplicadores) + 2):
            kc = f'{get_column_letter(j)}${g}'
            r = f'$A{i}'
            anuidade = ANUIDADE.format(r=r)
            opex_k = f'IF(OPEX_MODO="{OPEX_ANUAL_TEXTO}",OPEX_ANUAL,OPEX_PCT*CAPEX*{kc})'
            residual = f'{kc}*VALOR_RESIDUAL/(1+{r})^N_ANOS'
            if lrcap:
                formula = (f'=({kc}*CAPEX+NPV({r},CUSTOS_SEM_OPEX)+{opex_k}*{anuidade}-{residual})/{anuidade}')
            else:
                formula = (f'=-{kc}*CAPEX+NPV({r},RECEITA_ANOS)-NPV({r},CUSTOS_SEM_OPEX)'
                           f'-{opex_k}*{anuidade}+{residual}')
            ws.cell(row=i, column=j, value=formula).number_format = FMT_RS
    _larguras(ws, [34, 18, 18, 20, 20, 18])


# ---------------------------------------------------------------------------
# ponto de entrada
# ---------------------------------------------------------------------------
def gerar_planilha(resultado: dict, nome_projeto: str, business_model: str) -> bytes:
    """Monta o .xlsx a partir do dict de resultado salvo de uma simulação."""
    lrcap = business_model == 'lrcap'
    n = len(resultado['trajetoria_15_anos'])
    wb = Workbook()
    _aba_premissas(wb, resultado, nome_projeto, business_model, lrcap)
    fis = _aba_fisica(wb, resultado, lrcap)
    fluxo = _aba_fluxo(wb, n, fis, lrcap)
    _aba_resultados(wb, resultado, fluxo, lrcap)
    _aba_sensibilidades(wb, lrcap)
    wb.calculation.fullCalcOnLoad = True  # Excel calcula tudo ao abrir (o arquivo não leva valores em cache)
    saida = BytesIO()
    wb.save(saida)
    return saida.getvalue()
