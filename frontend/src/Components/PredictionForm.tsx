import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, predictionApi } from '../Services/predictionApi'
import type {
  MachineType,
  PredictionInput,
  PredictionResponse,
} from '../Types/prediction'

interface PredictionFormProps {
  onPrediction: (prediction: PredictionResponse) => void
}

type FormValues = {
  Type: MachineType
  'Air temperature [K]': string
  'Process temperature [K]': string
  'Rotational speed [rpm]': string
  'Torque [Nm]': string
  'Tool wear [min]': string
}

type FormErrors = Partial<Record<keyof FormValues, string>>

const INITIAL_VALUES: FormValues = {
  Type: 'L',
  'Air temperature [K]': '',
  'Process temperature [K]': '',
  'Rotational speed [rpm]': '',
  'Torque [Nm]': '',
  'Tool wear [min]': '',
}

const validate = (values: FormValues): FormErrors => {
  const errors: FormErrors = {}
  const positiveFields: Array<
    Exclude<keyof FormValues, 'Type' | 'Tool wear [min]'>
  > = [
    'Air temperature [K]',
    'Process temperature [K]',
    'Rotational speed [rpm]',
    'Torque [Nm]',
  ]

  for (const field of positiveFields) {
    const value = Number(values[field])
    if (values[field].trim() === '') {
      errors[field] = 'This value is required.'
    } else if (!Number.isFinite(value) || value <= 0) {
      errors[field] = 'Enter a number greater than 0.'
    }
  }

  const toolWear = Number(values['Tool wear [min]'])
  if (values['Tool wear [min]'].trim() === '') {
    errors['Tool wear [min]'] = 'This value is required.'
  } else if (!Number.isFinite(toolWear) || toolWear < 0) {
    errors['Tool wear [min]'] = 'Enter a number greater than or equal to 0.'
  }

  return errors
}

export function PredictionForm({ onPrediction }: PredictionFormProps) {
  const [values, setValues] = useState<FormValues>(INITIAL_VALUES)
  const [errors, setErrors] = useState<FormErrors>({})
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const updateValue = (field: keyof FormValues, value: string) => {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => ({ ...current, [field]: undefined }))
    setSubmitError(null)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const nextErrors = validate(values)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    const input: PredictionInput = {
      Type: values.Type,
      'Air temperature [K]': Number(values['Air temperature [K]']),
      'Process temperature [K]': Number(values['Process temperature [K]']),
      'Rotational speed [rpm]': Number(values['Rotational speed [rpm]']),
      'Torque [Nm]': Number(values['Torque [Nm]']),
      'Tool wear [min]': Number(values['Tool wear [min]']),
    }

    setSubmitting(true)
    setSubmitError(null)
    try {
      const prediction = await predictionApi.predict(input)
      onPrediction(prediction)
    } catch (error) {
      setSubmitError(
        error instanceof ApiError
          ? error.message
          : 'Prediction failed. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  const fieldProps = (field: keyof FormValues) => ({
    value: values[field],
    onChange: (
      event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>,
    ) => updateValue(field, event.target.value),
    'aria-invalid': Boolean(errors[field]),
    'aria-describedby': errors[field] ? `${field}-error` : undefined,
  })

  return (
    <section className="panel prediction-form-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Machine analysis</p>
          <h2>Analyze a machine</h2>
        </div>
        <span className="form-step">6 measurements</span>
      </div>

      <form onSubmit={handleSubmit} noValidate>
        <div className="form-grid">
          <label className="field">
            <span>Type</span>
            <select {...fieldProps('Type')}>
              <option value="L">L - Low</option>
              <option value="M">M - Medium</option>
              <option value="H">H - High</option>
            </select>
          </label>

          <label className="field">
            <span>Air temperature [K]</span>
            <input
              type="number"
              step="0.1"
              min="0"
              placeholder="e.g. 298.1"
              {...fieldProps('Air temperature [K]')}
            />
            {errors['Air temperature [K]'] && (
              <small id="Air temperature [K]-error" className="field-error">
                {errors['Air temperature [K]']}
              </small>
            )}
          </label>

          <label className="field">
            <span>Process temperature [K]</span>
            <input
              type="number"
              step="0.1"
              min="0"
              placeholder="e.g. 308.6"
              {...fieldProps('Process temperature [K]')}
            />
            {errors['Process temperature [K]'] && (
              <small id="Process temperature [K]-error" className="field-error">
                {errors['Process temperature [K]']}
              </small>
            )}
          </label>

          <label className="field">
            <span>Rotational speed [rpm]</span>
            <input
              type="number"
              step="1"
              min="1"
              placeholder="e.g. 1551"
              {...fieldProps('Rotational speed [rpm]')}
            />
            {errors['Rotational speed [rpm]'] && (
              <small id="Rotational speed [rpm]-error" className="field-error">
                {errors['Rotational speed [rpm]']}
              </small>
            )}
          </label>

          <label className="field">
            <span>Torque [Nm]</span>
            <input
              type="number"
              step="0.1"
              min="0"
              placeholder="e.g. 42.8"
              {...fieldProps('Torque [Nm]')}
            />
            {errors['Torque [Nm]'] && (
              <small id="Torque [Nm]-error" className="field-error">
                {errors['Torque [Nm]']}
              </small>
            )}
          </label>

          <label className="field">
            <span>Tool wear [min]</span>
            <input
              type="number"
              step="1"
              min="0"
              placeholder="e.g. 0"
              {...fieldProps('Tool wear [min]')}
            />
            {errors['Tool wear [min]'] && (
              <small id="Tool wear [min]-error" className="field-error">
                {errors['Tool wear [min]']}
              </small>
            )}
          </label>
        </div>

        {submitError && (
          <div className="alert alert-error" role="alert">
            {submitError}
          </div>
        )}

        <button className="primary-button" type="submit" disabled={submitting}>
          {submitting ? 'Analyzing…' : 'Analyze Machine'}
        </button>
      </form>
    </section>
  )
}
