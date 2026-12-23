import { useCallback, useEffect, useState } from 'react'
import { Header } from '../Components/Header'
import { PredictionForm } from '../Components/PredictionForm'
import { PredictionHistory } from '../Components/PredictionHistory'
import { PredictionResult } from '../Components/PredictionResult'
import { ShapExplanation } from '../Components/ShapExplanation'
import { StatsCards } from '../Components/StatsCards'
import { ApiError, predictionApi } from '../Services/predictionApi'
import type {
  HealthStatus,
  PredictionHistory as PredictionHistoryRecord,
  PredictionResponse,
  PredictionStats,
} from '../Types/prediction'

const errorMessage = (error: unknown, fallback: string) =>
  error instanceof ApiError ? error.message : fallback

export function PredictGuardPage() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [healthLoading, setHealthLoading] = useState(true)
  const [healthError, setHealthError] = useState<string | null>(null)

  const [history, setHistory] = useState<PredictionHistoryRecord[]>([])
  const [historyLoading, setHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState<string | null>(null)

  const [stats, setStats] = useState<PredictionStats | null>(null)
  const [statsLoading, setStatsLoading] = useState(true)
  const [statsError, setStatsError] = useState<string | null>(null)

  const [currentPrediction, setCurrentPrediction] =
    useState<PredictionResponse | null>(null)
  const [selectedDetail, setSelectedDetail] =
    useState<PredictionHistoryRecord | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const loadHealth = useCallback(async () => {
    setHealthLoading(true)
    setHealthError(null)
    try {
      setHealth(await predictionApi.health())
    } catch (error) {
      setHealth(null)
      setHealthError(errorMessage(error, 'Unable to check backend connection.'))
    } finally {
      setHealthLoading(false)
    }
  }, [])

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true)
    setHistoryError(null)
    try {
      setHistory(await predictionApi.history())
    } catch (error) {
      setHistory([])
      setHistoryError(errorMessage(error, 'Unable to load prediction history.'))
    } finally {
      setHistoryLoading(false)
    }
  }, [])

  const loadStats = useCallback(async () => {
    setStatsLoading(true)
    setStatsError(null)
    try {
      setStats(await predictionApi.stats())
    } catch (error) {
      setStats(null)
      setStatsError(errorMessage(error, 'Unable to load prediction statistics.'))
    } finally {
      setStatsLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void Promise.all([loadHealth(), loadHistory(), loadStats()])
    }, 0)
    return () => window.clearTimeout(timer)
  }, [loadHealth, loadHistory, loadStats])

  const handlePrediction = async (prediction: PredictionResponse) => {
    setCurrentPrediction(prediction)
    setSelectedDetail(null)
    setDetailError(null)
    await Promise.all([loadHistory(), loadStats()])
  }

  const handleViewDetail = async (predictionId: string) => {
    setDetailLoading(true)
    setDetailError(null)
    setSelectedDetail(null)
    try {
      setSelectedDetail(await predictionApi.detail(predictionId))
    } catch (error) {
      setDetailError(
        errorMessage(error, 'Unable to load prediction details.'),
      )
    } finally {
      setDetailLoading(false)
    }
  }

  return (
    <div className="app-shell">
      <Header
        health={health}
        healthError={healthError}
        loading={healthLoading}
      />

      <main>
        <section className="hero-section">
          <div>
            <p className="eyebrow">Industrial maintenance intelligence</p>
            <h1>Predict failures before they stop production.</h1>
            <p className="hero-copy">
              Turn machine telemetry into clear operating insights and identify
              risks before they affect production.
            </p>
          </div>
        </section>

        <div className="workspace-grid">
          <PredictionForm
            onPrediction={(prediction) => {
              void handlePrediction(prediction)
            }}
          />

          {currentPrediction ? (
            <div className="result-stack">
              <PredictionResult prediction={currentPrediction} />
              <ShapExplanation explanation={currentPrediction.explanation} />
            </div>
          ) : (
            <section className="panel empty-result">
              <p className="eyebrow">Prediction result</p>
              <h2>Awaiting machine analysis</h2>
              <p>
                Complete the six model features and run an analysis to see the
                real backend result and SHAP explanation.
              </p>
            </section>
          )}
        </div>

        <StatsCards
          stats={stats}
          loading={statsLoading}
          error={statsError}
        />

        <PredictionHistory
          history={history}
          loading={historyLoading}
          error={historyError}
          onViewDetail={(predictionId) => {
            void handleViewDetail(predictionId)
          }}
          detailLoading={detailLoading}
        />

        {detailError && (
          <div className="alert alert-error" role="alert">
            {detailError}
          </div>
        )}

        {selectedDetail && (
          <section className="detail-section">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Selected record</p>
                <h2>Prediction Details</h2>
              </div>
            </div>
            <div className="workspace-grid">
              <PredictionResult prediction={selectedDetail} />
              <ShapExplanation explanation={selectedDetail.explanation} />
            </div>
          </section>
        )}
      </main>

    </div>
  )
}
