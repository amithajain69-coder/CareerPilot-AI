import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { Button } from './Button'
import { Card } from './Card'
import { Input } from './Input'
import { Modal } from './Modal'
import { ScoreRing } from './ScoreRing'
import { Skeleton } from './Skeleton'
import { Toast } from './Toast'

describe('reusable UI components', () => {
  it('associates input labels and validation messages', () => {
    render(
      <Input
        error="Enter a valid email."
        id="email"
        label="Email address"
        type="email"
      />,
    )

    expect(screen.getByLabelText('Email address')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByText('Enter a valid email.')).toBeInTheDocument()
  })

  it('renders a loading button as busy and disabled', () => {
    render(<Button loading>Saving</Button>)

    expect(screen.getByRole('button', { name: 'Saving' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving' })).toHaveAttribute(
      'aria-busy',
      'true',
    )
  })

  it('exposes a score ring with a bounded accessible score', () => {
    render(<ScoreRing score={125} label="Resume score" />)

    expect(
      screen.getByRole('img', { name: 'Resume score: 100 out of 100' }),
    ).toBeInTheDocument()
  })

  it('provides an accessible modal and closes it on Escape', () => {
    function ModalExample() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button onClick={() => setOpen(true)}>Open modal</button>
          <Modal onClose={() => setOpen(false)} open={open} title="Delete resume">
            <p>This action cannot be undone.</p>
          </Modal>
        </>
      )
    }

    render(<ModalExample />)
    const trigger = screen.getByRole('button', { name: 'Open modal' })
    trigger.focus()
    fireEvent.click(trigger)

    const dialog = screen.getByRole('dialog', { name: 'Delete resume' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(screen.getByRole('button', { name: 'Close dialog' })).toHaveFocus()
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })

  it('marks errors as alerts and skeletons as decorative', () => {
    const onDismiss = vi.fn()
    const { container } = render(
      <>
        <Toast
          message="Try again."
          onDismiss={onDismiss}
          title="Upload failed"
          variant="error"
        />
        <Skeleton variant="block" />
        <Card>Content</Card>
      </>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent('Upload failed')
    expect(container.querySelector('.skeleton')).toHaveAttribute(
      'aria-hidden',
      'true',
    )
    expect(screen.getByText('Content')).toBeInTheDocument()
  })
})
