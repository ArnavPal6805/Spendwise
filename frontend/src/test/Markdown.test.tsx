import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown } from '../components/Markdown'

describe('Markdown', () => {
  it('renders lists and emphasis', () => {
    const { container } = render(<Markdown text={'You spent **₹5,000** on food.\n\n- Dining: 60%\n- Groceries: 40%'} />)
    expect(screen.getByText('₹5,000').tagName).toBe('STRONG')
    expect(container.querySelectorAll('li')).toHaveLength(2)
  })
  it('never renders raw HTML from model output', () => {
    const { container } = render(<Markdown text={'<img src=x onerror="alert(1)"> hello'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).toContain('<img')
  })
})
