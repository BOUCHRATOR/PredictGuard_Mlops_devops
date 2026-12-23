import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, predictionApi } from './predictionApi'

const validPrediction = {
  prediction: 0,
  prediction_label: 'Normal',
  failure_probability: 0.12,
  threshold: 0.3,
  message: 'Normal operation.',
  explanation: {
    available: true,
    base_value: 0.1,
    explained_value: 0.12,
    features: [
      {
        feature: 'Type',
        value: 'L',
        shap_value: 0.02,
        impact: 'increases_failure',
      },
    ],
  },
  prediction_id: '123e4567-e89b-12d3-a456-426614174000',
}

describe('predictionApi', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('posts the exact backend feature names', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(validPrediction), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const input = {
      Type: 'L' as const,
      'Air temperature [K]': 298.1,
      'Process temperature [K]': 308.6,
      'Rotational speed [rpm]': 1551,
      'Torque [Nm]': 42.8,
      'Tool wear [min]': 0,
    }

    await predictionApi.predict(input)

    expect(fetchMock).toHaveBeenCalledOnce()
    const request = fetchMock.mock.calls[0][1] as RequestInit
    expect(JSON.parse(request.body as string)).toEqual(input)
  })

  it('rejects an invalid backend response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ prediction: 'invalid' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await expect(predictionApi.history()).rejects.toBeInstanceOf(ApiError)
  })

  it('reports network failures clearly', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))

    await expect(predictionApi.stats()).rejects.toThrow(
      'Unable to reach the PredictGuard backend',
    )
  })
})
