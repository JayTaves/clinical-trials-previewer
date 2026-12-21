/** The label on all AI content: a four-pointed sparkle (our own drawing) and the words. */
export function AiLabel({ text = "AI-generated" }: { text?: string }) {
  return (
    <span className="badge badge-ai ai-label">
      <svg aria-hidden="true" viewBox="0 0 16 16" width="12" height="12" className="sparkle">
        <path d="M8 0C8.7 4.4 11.6 7.3 16 8C11.6 8.7 8.7 11.6 8 16C7.3 11.6 4.4 8.7 0 8C4.4 7.3 7.3 4.4 8 0Z" />
      </svg>
      {text}
    </span>
  );
}
