interface ScoreRingProps {
  percentage: number;
  score: number;
  maxScore: number;
}

export function ScoreRing({ percentage, score, maxScore }: ScoreRingProps) {
  const clamped = Math.max(0, Math.min(100, percentage));
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div className="relative flex h-36 w-36 shrink-0 items-center justify-center">
      <svg className="h-36 w-36 -rotate-90" viewBox="0 0 128 128" aria-hidden="true">
        <circle
          cx="64"
          cy="64"
          r={radius}
          fill="none"
          stroke="var(--color-border)"
          strokeWidth="10"
        />
        <circle
          cx="64"
          cy="64"
          r={radius}
          fill="none"
          stroke="var(--color-primary)"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-numeric text-2xl font-bold text-foreground">
          {Math.round(clamped)}%
        </span>
        <span className="font-numeric text-xs text-muted-foreground">
          {score}/{maxScore}
        </span>
      </div>
    </div>
  );
}
