import './LoadingSkeleton.css'

type LoadingSkeletonProps = {
  label: string
  variant?: 'cards' | 'dashboard' | 'rows' | 'compact'
}

export function LoadingSkeleton({ label, variant = 'cards' }: LoadingSkeletonProps) {
  const cardCount = variant === 'dashboard' ? 6 : variant === 'rows' ? 3 : variant === 'compact' ? 0 : 4

  return (
    <div className={`loading-skeleton loading-skeleton-${variant}`} role="status" aria-label={label}>
      <div className="loading-skeleton-shapes" aria-hidden="true">
        {variant !== 'compact' && (
          <>
            <div className="loading-skeleton-heading">
              <span />
              <span />
            </div>
            {variant === 'dashboard' && (
              <div className="loading-skeleton-stats">
                {Array.from({ length: 4 }, (_, index) => <span key={index} />)}
              </div>
            )}
          </>
        )}
        <div className="loading-skeleton-grid">
          {Array.from({ length: cardCount }, (_, index) => (
            <div className="loading-skeleton-card" key={index}>
              <span />
              <span />
              <span />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
