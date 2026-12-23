import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { predictionApi } from '../Services/predictionApi'
import { PredictionForm } from './PredictionForm'

vi.mock('../Services/predictionApi', () => ({
  ApiError: class ApiError extends Error {},
  predictionApi: {
    predict: vi.fn(),
  },
}))

describe('PredictionForm', () => {
  beforeEach(() => {
    vi.mocked(predictionApi.predict).mockReset()
  })

  it('blocks incomplete input and shows field errors', async () => {
    const user = userEvent.setup()
    render(<PredictionForm onPrediction={vi.fn()} />)

    await user.click(
      screen.getByRole('button', { name: 'Analyze Machine' }),
    )

    expect(screen.getAllByText('This value is required.')).toHaveLength(5)
    expect(predictionApi.predict).not.toHaveBeenCalled()
  })

  it('sends the six real model fields', async () => {
    const user = userEvent.setup()
    const onPrediction = vi.fn()
    vi.mocked(predictionApi.predict).mockResolvedValue({
      prediction: 0,
      prediction_label: 'Normal',
      failure_probability: 0.12,
      threshold: 0.3,
      message: 'Normal operation.',
      explanation: {
        available: false,
        message: 'SHAP unavailable.',
      },
      prediction_id: '123e4567-e89b-12d3-a456-426614174000',
    })

    render(<PredictionForm onPrediction={onPrediction} />)

    await user.type(screen.getByLabelText('Air temperature [K]'), '298.1')
    await user.type(screen.getByLabelText('Process temperature [K]'), '308.6')
    await user.type(screen.getByLabelText('Rotational speed [rpm]'), '1551')
    await user.type(screen.getByLabelText('Torque [Nm]'), '42.8')
    await user.type(screen.getByLabelText('Tool wear [min]'), '0')
    await user.click(
      screen.getByRole('button', { name: 'Analyze Machine' }),
    )

    expect(predictionApi.predict).toHaveBeenCalledWith({
      Type: 'L',
      'Air temperature [K]': 298.1,
      'Process temperature [K]': 308.6,
      'Rotational speed [rpm]': 1551,
      'Torque [Nm]': 42.8,
      'Tool wear [min]': 0,
    })
    expect(onPrediction).toHaveBeenCalled()
  })
})
