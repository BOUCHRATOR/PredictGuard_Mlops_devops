import type { HealthStatus } from '../Types/prediction'

interface HeaderProps {
  health: HealthStatus | null
  healthError: string | null
  loading: boolean
}

export function Header({ health, healthError, loading }: HeaderProps) {
  const connected = health?.status === 'healthy' && health.api === 'operational'

  return (
    <header className="app-header">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          PG
        </span>
        <div>
          <p className="brand-name">PredictGuard</p>
          <p className="brand-tagline">Intelligent Predictive Maintenance</p>
        </div>
      </div>
      <div
        className={`connection-status ${connected ? 'connected' : ''}`}
        role="status"
        aria-live="polite"
      >
        <span className="status-dot" />
        {loading
          ? 'Checking service…'
          : connected
            ? `Service available · model ${health.model_version.slice(0, 12)}`
            : healthError || 'Service unavailable'}
      </div>
    </header>
  )
}
