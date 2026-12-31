export type MachineType = 'L' | 'M' | 'H'

export interface PredictionInput {
  Type: MachineType
  'Air temperature [K]': number
  'Process temperature [K]': number
  'Rotational speed [rpm]': number
  'Torque [Nm]': number
  'Tool wear [min]': number
}

export type ContributionImpact =
  | 'increases_failure'
  | 'decreases_failure'
  | 'low_impact'

export interface FeatureContribution {
  feature: string
  value: number | string
  shap_value: number
  impact: ContributionImpact
}

export interface ExplanationAvailable {
  available: true
  base_value: number
  explained_value: number
  features: FeatureContribution[]
}

export interface ExplanationUnavailable {
  available: false
  message: string
}

export type PredictionExplanation =
  | ExplanationAvailable
  | ExplanationUnavailable

export interface PredictionResponse {
  prediction: 0 | 1
  prediction_label: 'Normal' | 'Failure detected'
  failure_probability: number
  threshold: number
  message: string
  explanation: PredictionExplanation
  prediction_id: string | null
}

export interface PredictionHistory extends PredictionResponse {
  prediction_id: string
  created_at: string
  machine_type: MachineType
  air_temperature_k: number
  process_temperature_k: number
  rotational_speed_rpm: number
  torque_nm: number
  tool_wear_min: number
}

export interface PredictionStats {
  total_predictions: number
  normal_predictions: number
  failure_predictions: number
  failure_rate: number
}

export interface HealthStatus {
  status: string
  api: string
  model: string
  model_version: string
  threshold: number
}
