interface ScoreRingProps {
  score: number
  label?: string
  size?: number
}

const RING_RADIUS = 42
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS

export function ScoreRing({
  score,
  label = 'Score',
  size = 120,
}: ScoreRingProps) {
  const normalizedScore = Number.isFinite(score)
    ? Math.min(100, Math.max(0, Math.round(score)))
    : 0
  const dashOffset =
    RING_CIRCUMFERENCE * (1 - normalizedScore / 100)

  return (
    <svg
      aria-label={`${label}: ${normalizedScore} out of 100`}
      className="score-ring"
      height={size}
      role="img"
      viewBox="0 0 100 100"
      width={size}
    >
      <circle
        className="score-ring__track"
        cx="50"
        cy="50"
        r={RING_RADIUS}
      />
      <circle
        className="score-ring__value"
        cx="50"
        cy="50"
        r={RING_RADIUS}
        strokeDasharray={RING_CIRCUMFERENCE}
        strokeDashoffset={dashOffset}
        transform="rotate(-90 50 50)"
      />
      <text className="score-ring__number" textAnchor="middle" x="50" y="48">
        {normalizedScore}
      </text>
      <text className="score-ring__label" textAnchor="middle" x="50" y="64">
        {label}
      </text>
    </svg>
  )
}
