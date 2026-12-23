import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ShapExplanation } from './ShapExplanation'

describe('ShapExplanation', () => {
  it('renders the unavailable explanation fallback', () => {
    render(
      <ShapExplanation
        explanation={{
          available: false,
          message: 'SHAP explanation is unavailable.',
        }}
      />,
    )

    expect(
      screen.getByText('SHAP explanation is unavailable.'),
    ).toBeInTheDocument()
  })

  it('renders real feature contributions and impact labels', () => {
    render(
      <ShapExplanation
        explanation={{
          available: true,
          base_value: 0.1,
          explained_value: 0.2,
          features: [
            {
              feature: 'Type',
              value: 'H',
              shap_value: 0.08,
              impact: 'increases_failure',
            },
            {
              feature: 'Tool wear [min]',
              value: 20,
              shap_value: -0.02,
              impact: 'decreases_failure',
            },
          ],
        }}
      />,
    )

    expect(screen.getByText('Type')).toBeInTheDocument()
    expect(screen.getByText('increases failure')).toBeInTheDocument()
    expect(screen.getByText('decreases failure')).toBeInTheDocument()
  })
})
