import type { PredictionStats } from '../Types/prediction'

interface StatsCardsProps {
  stats: PredictionStats | null
  loading: boolean
  error: string | null
}

export function StatsCards({ stats, loading, error }: StatsCardsProps) {
  const cards = [
    { label: 'Total Predictions', value: stats?.total_predictions ?? '—' },
    { label: 'Normal Machines', value: stats?.normal_predictions ?? '—' },
    { label: 'Detected Failures', value: stats?.failure_predictions ?? '—' },
    {
      label: 'Failure Rate',
      value:
        stats === null
          ? '—'
          : `${(stats.failure_rate * 100).toFixed(1)}%`,
    },
  ]

  return (
    <section className="stats-section">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Operational overview</p>
          <h2>Prediction Statistics</h2>
        </div>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <div className="stats-grid" aria-busy={loading}>
        {cards.map((card) => (
          <article className="stat-card" key={card.label}>
            <span>{card.label}</span>
            <strong>{loading ? '…' : card.value}</strong>
          </article>
        ))}
      </div>
    </section>
  )
}
