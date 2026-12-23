import type { PredictionHistory } from '../Types/prediction'

interface PredictionHistoryProps {
  history: PredictionHistory[]
  loading: boolean
  error: string | null
  onViewDetail: (predictionId: string) => void
  detailLoading: boolean
}

const formatDate = (value: string) =>
  new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))

export function PredictionHistory({
  history,
  loading,
  error,
  onViewDetail,
  detailLoading,
}: PredictionHistoryProps) {
  return (
    <section className="panel history-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Recent activity</p>
          <h2>Prediction History</h2>
        </div>
        <span className="history-count">{history.length} records</span>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {loading ? (
        <div className="empty-state">Loading prediction history…</div>
      ) : history.length === 0 ? (
        <div className="empty-state">
          No predictions yet. Analyze a machine to create the first record.
        </div>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Prediction ID</th>
                <th>Date</th>
                <th>Machine type</th>
                <th>Status</th>
                <th>Failure probability</th>
                <th><span className="sr-only">Action</span></th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.prediction_id}>
                  <td className="mono" data-label="Prediction ID">
                    {item.prediction_id.slice(0, 8)}…
                  </td>
                  <td data-label="Date">{formatDate(item.created_at)}</td>
                  <td data-label="Machine type">{item.machine_type}</td>
                  <td data-label="Status">
                    <span className={`status-pill ${item.prediction === 1 ? 'failure' : 'normal'}`}>
                      {item.prediction_label}
                    </span>
                  </td>
                  <td data-label="Failure probability">
                    {(item.failure_probability * 100).toFixed(1)}%
                  </td>
                  <td data-label="Action">
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={detailLoading}
                      onClick={() => onViewDetail(item.prediction_id)}
                    >
                      View details
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
