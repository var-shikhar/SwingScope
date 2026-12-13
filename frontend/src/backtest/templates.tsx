import { Badge, cx } from '../ui/kit'
import type { BacktestRequest } from './types'

/** Ready-made strategies with fixed, published-style rules, so a backtest
 * starts from something sensible instead of an empty rule list. Every rule
 * stays editable below. */
export interface StrategyTemplate {
  id: string
  name: string
  summary: string
  evidence: string
  rules: Partial<BacktestRequest>
}

const base: Partial<BacktestRequest> = {
  side: 'long',
  exit_conditions: [],
  stop_type: 'none',
  stop_value: 0,
  target_type: 'none',
  target_value: 0,
  trail_type: 'none',
  trail_value: 0,
  max_bars: null,
  sizing: 'risk',
  size_value: 1,
  max_positions: 10,
}

const STRATEGY_TEMPLATES: StrategyTemplate[] = [
  {
    id: 'high_breakout',
    name: '52-week high breakout',
    summary: 'Buy a close above the 52-week high on 1.5× volume, above the 200-day SMA. Stop 2 ATR, trail 3 ATR, exit below the 50-day SMA.',
    evidence: 'Research: 52-week-high momentum (George & Hwang 2004; also found on NSE).',
    rules: {
      ...base,
      entry: [
        { type: 'new_high', params: { direction: 'high', bars: 252 } },
        { type: 'volume_spike', params: { multiple: 1.5, length: 50 } },
        { type: 'price_vs_ma', params: { op: 'above', ma: 'sma', length: 200 } },
      ],
      exit_conditions: [{ type: 'price_vs_ma', params: { op: 'below', ma: 'sma', length: 50 } }],
      stop_type: 'atr',
      stop_value: 2,
      trail_type: 'atr',
      trail_value: 3,
    },
  },
  {
    id: 'stage2_breakout',
    name: 'Stage 2 breakout (Minervini)',
    summary: 'Only stocks passing the trend template, buying a close above the 50-day high on volume. Stop 2 ATR, target 3R, exit below the 50-day SMA.',
    evidence: 'Practice built on momentum research: fewer, higher-quality trades.',
    rules: {
      ...base,
      entry: [
        { type: 'trend_template', params: {} },
        { type: 'new_high', params: { direction: 'high', bars: 50 } },
        { type: 'volume_spike', params: { multiple: 1.5, length: 50 } },
      ],
      exit_conditions: [{ type: 'price_vs_ma', params: { op: 'below', ma: 'sma', length: 50 } }],
      stop_type: 'atr',
      stop_value: 2,
      target_type: 'r',
      target_value: 3,
    },
  },
  {
    id: 'rsi2',
    name: 'RSI(2) mean reversion (Connors)',
    summary: 'Buy when RSI(2) drops below 10 while above the 200-day SMA; sell when the close is back above the 5-day SMA, or after 10 bars.',
    evidence: 'Backtests: high win rate (~70%) but low time in the market.',
    rules: {
      ...base,
      entry: [
        { type: 'price_vs_ma', params: { op: 'above', ma: 'sma', length: 200 } },
        { type: 'rsi', params: { op: '<', value: 10, length: 2 } },
      ],
      exit_conditions: [{ type: 'price_vs_ma', params: { op: 'above', ma: 'sma', length: 5 } }],
      max_bars: 10,
      sizing: 'pct_equity',
      size_value: 10,
    },
  },
  {
    id: 'ema_pullback',
    name: '20 EMA pullback',
    summary: 'In an uptrend, buy the close after a dip to the 20 EMA. Stop 1.5 ATR, target 2R, exit below the 50 EMA.',
    evidence: 'Practice: a common swing entry. Treat results as your own test.',
    rules: {
      ...base,
      entry: [{ type: 'ma_pullback', params: { ma: 'ema', length: 20, trend: 200 } }],
      exit_conditions: [{ type: 'price_vs_ma', params: { op: 'below', ma: 'ema', length: 50 } }],
      stop_type: 'atr',
      stop_value: 1.5,
      target_type: 'r',
      target_value: 2,
    },
  },
  {
    id: 'ytc_pullback',
    name: 'YTC pullback (Beggs)',
    summary: 'In a swing uptrend (higher highs and lows), buy the break of the prior bar after a 2+ bar pullback. Stop under the last 5 bars, target 2R. Best on intraday charts via Chart Strategy.',
    evidence: 'Practice: Lance Beggs’ YTC price action, turned into fixed rules. Treat results as your own test.',
    rules: {
      ...base,
      entry: [{ type: 'ytc_pb', params: { direction: 'long', trend_strength: 5, min_pb_bars: 2, away_atr: 0.5 } }],
      stop_type: 'swing',
      stop_value: 5,
      target_type: 'r',
      target_value: 2,
      max_bars: 20,
    },
  },
  {
    id: 'overnight_up_day',
    name: 'Overnight after an up day',
    summary: 'On a day that closes above its open, buy at the close and sell at the next open. Best on index futures or index ETFs (Nifty, Bank Nifty).',
    evidence: 'Own research on Nifty 50, 2017 to 2026: about +0.06% a trade after costs in 2023 to 2026 when selling at 9:20. Selling at the opening print looks better than you can get, so add about 0.02% slippage per side. One gap night can cost 5 to 9%.',
    rules: {
      ...base,
      entry: [{ type: 'close_vs_open', params: { op: 'above' } }],
      timing: 'overnight',
      sizing: 'pct_equity',
      size_value: 100,
      max_positions: 1,
    },
  },
]

export function StrategyTemplates({
  current,
  onPick,
}: {
  current: string
  onPick: (t: StrategyTemplate) => void
}) {
  return (
    <section className="rounded-2xl border border-line bg-surface p-4 shadow-card">
      <h3 className="mb-0.5 text-[14px] font-semibold text-fg">Start from a proven strategy</h3>
      <p className="mb-3 text-[12px] text-muted">Fills in the rules below; change anything after.</p>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {STRATEGY_TEMPLATES.map((t) => {
          const active = current === t.name
          const research = t.evidence.startsWith('Research') || t.evidence.startsWith('Backtests')
          return (
            <button
              key={t.id}
              onClick={() => onPick(t)}
              aria-pressed={active}
              className={cx(
                'flex cursor-pointer flex-col gap-1 rounded-xl border p-3 text-left transition-colors',
                active ? 'border-accent bg-accent-soft' : 'border-line bg-bg hover:border-muted',
              )}
            >
              <span className="flex items-center gap-2">
                <b className={cx('text-[14px] font-semibold', active ? 'text-accent' : 'text-fg')}>{t.name}</b>
                <span title={t.evidence} className="ml-auto shrink-0">
                  <Badge tone={research ? 'up' : 'neutral'} className="text-[10px]">
                    {research ? 'Tested' : 'Practice'}
                  </Badge>
                </span>
              </span>
              <span className="text-[12px] leading-snug text-muted">{t.summary}</span>
            </button>
          )
        })}
      </div>
    </section>
  )
}
