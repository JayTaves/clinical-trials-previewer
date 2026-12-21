import { useId } from "react";
import { Link } from "react-router-dom";

const Sparkle = () => (
  <svg aria-hidden="true" viewBox="0 0 16 16" width="12" height="12" className="sparkle">
    <path d="M8 0C8.7 4.4 11.6 7.3 16 8C11.6 8.7 8.7 11.6 8 16C7.3 11.6 4.4 8.7 0 8C4.4 7.3 7.3 4.4 8 0Z" />
  </svg>
);

/**
 * The label on all AI content: a four-pointed sparkle (our own drawing) and the words. With `iconOnly` the words are
 * for screen readers only; with `to` the label is a link, and `description` becomes its hover text and accessible
 * description.
 */
export function AiLabel({ text = "AI-generated", iconOnly = false, to, description }: {
  text?: string;
  iconOnly?: boolean;
  to?: string;
  description?: string;
}) {
  const id = useId();
  const words = iconOnly ? <span className="visually-hidden">{text}</span> : text;
  if (to) {
    return (
      <>
        <Link to={to} className="badge badge-ai ai-label ai-link" title={description} aria-describedby={description ? id : undefined}>
          <Sparkle />
          {words}
        </Link>
        {description && (
          <span id={id} hidden>
            {description}
          </span>
        )}
      </>
    );
  }
  return (
    <span className={`badge badge-ai ai-label${iconOnly ? " ai-icon" : ""}`}>
      <Sparkle />
      {words}
    </span>
  );
}
