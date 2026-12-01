'use client';

import { Cartao, CampoParametro, MetaCampo } from '@/components/parametros/CartaoParametros';
import TabelaCurvas from '@/components/parametros/TabelaCurvas';
import JanelasCargaDescarga from '@/components/parametros/JanelasCargaDescarga';
import { ConfigBESS, ModoOpex, SECOES_BESS } from '@/lib/inputSchema';
import { formatarNumeroBR } from '@/lib/numero';

/** Campo de OPEX fixo exibido para cada modo — o outro fica escondido (e ignorado pelo backend). */
const CAMPO_OPEX: Record<ModoOpex, string> = {
  percentual_capex: 'opex_fixo_pct_capex',
  valor_anual: 'opex_fixo_rs_ano',
};
const CAMPOS_OPEX = new Set(Object.values(CAMPO_OPEX));

function formatarReais(v: number): string {
  return v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
}

/** Escolha entre OPEX fixo em % do CAPEX ou valor anual em R$, com a conversão
 * para o outro modo como referência. A TUST é somada à parte nos dois casos. */
function SeletorOpex({
  modo, capex, pct, valorAnual, onChange,
}: {
  modo: ModoOpex;
  capex: number;
  pct: number;
  valorAnual: number;
  onChange: (modo: ModoOpex) => void;
}) {
  const opcoes: { valor: ModoOpex; rotulo: string }[] = [
    { valor: 'percentual_capex', rotulo: '% do CAPEX' },
    { valor: 'valor_anual', rotulo: 'R$/ano' },
  ];
  const referencia =
    modo === 'percentual_capex'
      ? `= ${formatarReais(pct * capex)}/ano`
      : capex > 0
        ? `≈ ${formatarNumeroBR(Math.round((valorAnual / capex) * 10000) / 100)} % do CAPEX`
        : '';
  return (
    <div className="mt-1 grid grid-cols-[1fr_8.5rem] items-center gap-2 py-[3px]">
      <span className="text-xs leading-tight text-muted" title="A TUST é somada ao OPEX fixo nos dois modos.">
        OPEX fixo informado em
      </span>
      <div className="flex rounded border border-line bg-panel-2 p-0.5" role="group" aria-label="Modo do OPEX fixo">
        {opcoes.map((o) => (
          <button
            key={o.valor}
            type="button"
            aria-pressed={modo === o.valor}
            onClick={() => onChange(o.valor)}
            className={`flex-1 whitespace-nowrap rounded-sm px-1.5 py-0.5 text-[11px] font-medium transition-colors ${
              modo === o.valor ? 'bg-accent text-on-accent' : 'text-muted hover:text-ink'
            }`}
          >
            {o.rotulo}
          </button>
        ))}
      </div>
      {referencia && <span className="col-start-2 -mt-0.5 text-right text-[10.5px] text-muted-2">{referencia}</span>}
    </div>
  );
}

interface Secao {
  titulo: string;
  campos: MetaCampo[];
}

export interface LayoutParametros {
  /** Três colunas de parâmetros técnicos, cada uma com títulos de seção de SECOES_BESS. */
  colunasTecnicas: [string[], string[], string[]];
  /** Campos técnicos fixados pelo modelo (só leitura). */
  camposFixos: (keyof ConfigBESS)[];
  /** Cartão de janelas fixas de carga/descarga (só LRCAP). */
  janelas: boolean;
}

export const LAYOUT_LRCAP: LayoutParametros = {
  colunasTecnicas: [
    ['Dimensionamento e C-rate', 'Janela operacional de SOC', 'Resolução temporal e prazo'],
    ['Cadeia de perdas (bateria até o POI)', 'Temperatura'],
    ['Disponibilidade', 'Augmentation'],
  ],
  camposFixos: [],
  janelas: true,
};

/** Autônomo, Colocalizado e Arbitragem C&I: despacho por preço, sem janelas
 * fixas nem augmentation; o motor exige passo de 1 h e o ano inteiro (365 dias). */
export const LAYOUT_PRECO: LayoutParametros = {
  colunasTecnicas: [
    ['Dimensionamento e C-rate', 'Janela operacional de SOC', 'Resolução temporal e prazo'],
    ['Cadeia de perdas (bateria até o POI)'],
    ['Temperatura', 'Disponibilidade'],
  ],
  camposFixos: ['delta_t_h', 'dias_simulados_por_ano'],
  janelas: false,
};

const SECOES_TECNICAS = new Map(SECOES_BESS.map((s) => [s.titulo, s]));

interface Props {
  layout: LayoutParametros;
  bess: ConfigBESS;
  financeiro: Record<string, unknown>;
  secoesFinanceiras: Secao[];
  onChangeBess: (alteracoes: Partial<ConfigBESS>) => void;
  onChangeFinanceiro: (chave: string, valor: number | string) => void;
}

/** Todos os parâmetros visíveis ao mesmo tempo: 3 colunas técnicas + 1
 * financeira, curvas por ano em tabela larga e (LRCAP) as janelas fixas. */
export default function GradeParametros({
  layout, bess, financeiro, secoesFinanceiras, onChangeBess, onChangeFinanceiro,
}: Props) {
  const valoresBess = bess as unknown as Record<string, number>;
  // Projetos salvos antes da opção de OPEX anual não têm esses campos: valem os padrões.
  const modoOpex = (financeiro.opex_modo as ModoOpex | undefined) ?? 'percentual_capex';
  const valorFinanceiro = (chave: string) => (financeiro[chave] as number | undefined) ?? 0;

  function cartaoTecnico(titulo: string) {
    const secao = SECOES_TECNICAS.get(titulo);
    if (!secao) return null;
    return (
      <Cartao key={titulo} titulo={titulo}>
        {secao.campos.map((meta) => (
          <CampoParametro
            key={meta.chave as string}
            meta={meta}
            valor={valoresBess[meta.chave as string]}
            onChange={(v) => onChangeBess({ [meta.chave]: v })}
            fixo={layout.camposFixos.includes(meta.chave as keyof ConfigBESS)}
          />
        ))}
        {titulo === 'Dimensionamento e C-rate' && (
          <p className="mt-1.5 rounded bg-panel-2 px-2 py-1.5 text-[11.5px] text-muted">
            Potência {formatarNumeroBR(Math.round(bess.capacidade_nominal_mwh * bess.c_rate * 100) / 100)} MW · duração{' '}
            {formatarNumeroBR(Math.round((100 / bess.c_rate)) / 100)} h
          </p>
        )}
      </Cartao>
    );
  }

  return (
    <div className="grid grid-cols-1 items-start gap-3 md:grid-cols-2 xl:grid-cols-4">
      <p className="hidden text-[11px] font-semibold uppercase tracking-wider text-muted-2 xl:col-span-3 xl:block">
        Parâmetros técnicos
      </p>
      <p className="hidden text-[11px] font-semibold uppercase tracking-wider text-muted-2 xl:block">
        Parâmetros financeiros
      </p>

      {layout.colunasTecnicas.map((titulos, i) => (
        <div key={i} className="flex flex-col gap-3">
          {titulos.map(cartaoTecnico)}
        </div>
      ))}

      <div className="flex flex-col gap-3">
        {secoesFinanceiras.map((secao) => (
          <Cartao key={secao.titulo} titulo={secao.titulo} financeiro>
            {secao.campos.map((meta) => {
              const chave = meta.chave as string;
              if (CAMPOS_OPEX.has(chave) && chave !== CAMPO_OPEX[modoOpex]) return null;
              const campo = (
                <CampoParametro
                  key={chave}
                  meta={meta}
                  valor={valorFinanceiro(chave)}
                  onChange={(v) => onChangeFinanceiro(chave, v)}
                />
              );
              if (!CAMPOS_OPEX.has(chave)) return campo;
              return (
                <div key={chave}>
                  <SeletorOpex
                    modo={modoOpex}
                    capex={valorFinanceiro('capex_total_rs')}
                    pct={valorFinanceiro('opex_fixo_pct_capex')}
                    valorAnual={valorFinanceiro('opex_fixo_rs_ano')}
                    onChange={(m) => onChangeFinanceiro('opex_modo', m)}
                  />
                  {campo}
                </div>
              );
            })}
          </Cartao>
        ))}
      </div>

      <TabelaCurvas
        rte={bess.mean_rte_por_ano}
        soh={bess.soh_referencia_por_ano}
        prazoAnos={bess.prazo_anos}
        onChange={onChangeBess}
      />

      {layout.janelas && <JanelasCargaDescarga bess={bess} onChange={(chave, v) => onChangeBess({ [chave]: v })} />}
    </div>
  );
}
