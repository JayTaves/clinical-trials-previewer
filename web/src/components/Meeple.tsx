/** A generic board-game pawn: round head, wide body with splayed arms, two legs. Our own drawing. */
export function Meeple({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" className={filled ? "meeple filled" : "meeple"}>
      <path d="M12 2.5a3.6 3.6 0 0 1 3.6 3.6c0 1-.4 1.9-1 2.5 2.6.5 6.3 1.7 7 3.4.4 1-.4 1.7-1.6 1.7h-3.3l2.6 6.5c.3.8-.3 1.3-1.1 1.3h-3.1L12 17.2l-3.1 4.3H5.8c-.8 0-1.4-.5-1.1-1.3l2.6-6.5H4c-1.2 0-2-.7-1.6-1.7.7-1.7 4.4-2.9 7-3.4a3.6 3.6 0 0 1-1-2.5A3.6 3.6 0 0 1 12 2.5Z" />
    </svg>
  );
}
