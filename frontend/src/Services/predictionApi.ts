import type {
  HealthStatus,
  PredictionHistory,
  PredictionInput,
  PredictionResponse,
  PredictionStats,
} from '../Types/prediction'

const API_URL = (
  import.meta.env.VITE_API_URL?.trim() || 'http://127.0.0.1:8000'
).replace(/\/$/, '')

export class ApiError extends Error {
  readonly status?: number

  constructor(
    message: string,
    status?: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

type UnknownRecord = Record<string, unknown>

const isRecord = (value: unknown): value is UnknownRecord =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

const isFiniteNumber = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value)

const isMachineType = (value: unknown): value is 'L' | 'M' | 'H' =>
  value === 'L' || value === 'M' || value === 'H'

const hasRequiredStrings = (
  value: UnknownRecord,
  keys: string[],
): boolean => keys.every((key) => typeof value[key] === 'string')

const isFeatureContribution = (value: unknown): boolean => {
  if (!isRecord(value)) return false
  return (
    typeof value.feature === 'string' &&
    (isFiniteNumber(value.value) || typeof value.value === 'string') &&
    isFiniteNumber(value.shap_value) &&
    (value.impact === 'increases_failure' ||
      value.impact === 'decreases_failure' ||
      value.impact === 'low_impact')
  )
}

const isExplanation = (value: unknown): boolean => {
  if (!isRecord(value)) return false
  if (value.available === false) {
    return typeof value.message === 'string'
  }
  if (value.available !== true) return false
  return (
    isFiniteNumber(value.base_value) &&
    isFiniteNumber(value.explained_value) &&
    Array.isArray(value.features) &&
    value.features.every(isFeatureContribution)
  )
}

const isPredictionResponse = (value: unknown): value is PredictionResponse => {
  if (!isRecord(value)) return false
  return (
    (value.prediction === 0 || value.prediction === 1) &&
    (value.prediction_label === 'Normal' ||
      value.prediction_label === 'Failure detected') &&
    isFiniteNumber(value.failure_probability) &&
    value.failure_probability >= 0 &&
    value.failure_probability <= 1 &&
    isFiniteNumber(value.threshold) &&
    typeof value.message === 'string' &&
    isExplanation(value.explanation) &&
    (typeof value.prediction_id === 'string' || value.prediction_id === null)
  )
}

const isPredictionHistory = (value: unknown): value is PredictionHistory => {
  if (!isPredictionResponse(value) || !isRecord(value)) return false
  return (
    typeof value.prediction_id === 'string' &&
    typeof value.created_at === 'string' &&
    isMachineType(value.machine_type) &&
    isFiniteNumber(value.air_temperature_k) &&
    isFiniteNumber(value.process_temperature_k) &&
    isFiniteNumber(value.rotational_speed_rpm) &&
    isFiniteNumber(value.torque_nm) &&
    isFiniteNumber(value.tool_wear_min)
  )
}

const isPredictionStats = (value: unknown): value is PredictionStats => {
  if (!isRecord(value)) return false
  return (
    isFiniteNumber(value.total_predictions) &&
    isFiniteNumber(value.normal_predictions) &&
    isFiniteNumber(value.failure_predictions) &&
    isFiniteNumber(value.failure_rate) &&
    Number.isInteger(value.total_predictions) &&
    Number.isInteger(value.normal_predictions) &&
    Number.isInteger(value.failure_predictions)
  )
}

const isHealthStatus = (value: unknown): value is HealthStatus => {
  if (!isRecord(value)) return false
  return (
    hasRequiredStrings(value, ['status', 'api', 'model']) &&
    isFiniteNumber(value.threshold)
  )
}

const parseErrorMessage = async (response: Response): Promise<string> => {
  try {
    const body: unknown = await response.json()
    if (isRecord(body) && typeof body.detail === 'string') {
      return body.detail
    }
  } catch {
    return 'The server returned an unreadable error.'
  }
  return `Request failed with status ${response.status}.`
}

const requestJson = async <T>(
  path: string,
  validator: (value: unknown) => value is T,
  options?: RequestInit,
): Promise<T> => {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options?.body ? { 'Content-Type': 'application/json' } : {}),
        ...options?.headers,
      },
    })
  } catch {
    throw new ApiError(
      'Unable to reach the PredictGuard backend. Check that FastAPI is running.',
    )
  }

  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), response.status)
  }

  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError('The backend returned an invalid JSON response.')
  }

  if (!validator(body)) {
    throw new ApiError('The backend returned an invalid response format.')
  }
  return body
}

export const predictionApi = {
  health: () =>
    requestJson('/health', isHealthStatus),

  predict: (input: PredictionInput) =>
    requestJson('/predict', isPredictionResponse, {
      method: 'POST',
      body: JSON.stringify(input),
    }),

  history: () =>
    requestJson('/predictions?skip=0&limit=100', (value): value is PredictionHistory[] =>
      Array.isArray(value) && value.every(isPredictionHistory),
    ),

  detail: (predictionId: string) =>
    requestJson(
      `/predictions/${encodeURIComponent(predictionId)}`,
      isPredictionHistory,
    ),

  stats: () =>
    requestJson('/predictions/stats', isPredictionStats),
}
