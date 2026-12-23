import type {
  PredictionExplanation,
  FeatureContribution,
} from '../Types/prediction'

interface ShapExplanationProps {
  explanation: PredictionExplanation
}

const formatValue = (value: number | string) =>
  typeof value === 'number' ? value.toLocaleString() : value

const contributionColor = (item: FeatureContribution) =>
  item.impact === 'increases_failure'
    ? 'positive'
    : item.impact === 'decreases_failure'
      ? 'negative'
      : 'neutral'

export function ShapExplanation({ explanation }: ShapExplanationProps) {
  if (!explanation.available) {
    return (
      <section className="panel explanation-panel">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Contribution analysis</p>
            <h2>Prediction Explanation</h2>
          </div>
        </div>
        <div className="alert alert-neutral">
          {explanation.message}
        </div>
      </section>
    )
  }

  const maxContribution = Math.max(
    ...explanation.features.map((item) => Math.abs(item.shap_value)),
    0,
  )

  return (
    <section className="panel explanation-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Contribution analysis</p>
          <h2>Prediction Explanation</h2>
        </div>
        <span className="model-badge">SHAP</span>
      </div>

      <div className="shap-list">
        {explanation.features.map((item) => {
          const width =
            maxContribution > 0
              ? (Math.abs(item.shap_value) / maxContribution) * 100
              : 0
          const impact = contributionColor(item)
          return (
            <div className="shap-row" key={item.feature}>
              <div className="shap-label">
                <strong>{item.feature}</strong>
                <span>Value: {formatValue(item.value)}</span>
              </div>
              <div className="shap-track" aria-label={`${item.feature} SHAP contribution`}>
                <span
                  className={`shap-bar ${impact}`}
                  style={{ width: `${width}%` }}
                />
              </div>
              <div className="shap-value">
                <strong>{item.shap_value >= 0 ? '+' : ''}{item.shap_value.toFixed(3)}</strong>
                <span>{item.impact.replaceAll('_', ' ')}</span>
              </div>
            </div>
          )
        })}
      </div>

      <div className="shap-legend">
        <span><i className="legend-positive" />Positive: increases failure score</span>
        <span><i className="legend-negative" />Negative: decreases failure score</span>
        <span><i className="legend-neutral" />Low impact</span>
      </div>
      <p className="interpretation-note">
        SHAP contributions describe this local model output; they do not establish
        a physical causal relationship.
      </p>
    </section>
  )
}
