import type { PredictionResponse } from '../Types/prediction'

interface PredictionResultProps {
  prediction: PredictionResponse
}

export function PredictionResult({ prediction }: PredictionResultProps) {
  const failure = prediction.prediction === 1
  const probability = prediction.failure_probability * 100

  return (
    <section className={`panel result-panel ${failure ? 'failure' : 'normal'}`}>
      <div className="result-status">
        <span className="result-icon" aria-hidden="true">
          {failure ? '!' : '✓'}
        </span>
        <div>
          <p className="eyebrow">Prediction status</p>
          <h2>{prediction.prediction_label}</h2>
        </div>
      </div>

      <div className="probability-block">
        <div className="probability-heading">
          <span>Failure probability</span>
          <strong>{probability.toFixed(1)}%</strong>
        </div>
        <div className="probability-track" aria-hidden="true">
          <span style={{ width: `${probability}%` }} />
        </div>
      </div>

      <p className="result-message">{prediction.message}</p>
    </section>
  )
}
