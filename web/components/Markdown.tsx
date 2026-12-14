// Tiny, safe markdown renderer for AI replies: bold, bullet lists, paragraphs. No HTML injection.
import { Fragment } from "react";

function inline(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((p, i) => (p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : <Fragment key={i}>{p}</Fragment>));
}

export function Markdown({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/);
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {blocks.map((b, i) => {
        const lines = b.split("\n");
        const bullets = lines.filter((l) => /^\s*([-*]|\d+\.)\s/.test(l));
        if (bullets.length && bullets.length === lines.length - (/^\s*([-*]|\d+\.)\s/.test(lines[0]) ? 0 : 1)) {
          const head = /^\s*([-*]|\d+\.)\s/.test(lines[0]) ? null : lines[0];
          return (
            <div key={i}>
              {head && <p>{inline(head)}</p>}
              <ul className="ml-4 list-disc space-y-0.5">{bullets.map((l, j) => <li key={j}>{inline(l.replace(/^\s*([-*]|\d+\.)\s/, ""))}</li>)}</ul>
            </div>
          );
        }
        return <p key={i} className="whitespace-pre-wrap">{inline(b)}</p>;
      })}
    </div>
  );
}
