export type SnippetLimits = {
  data_nosnippet_evidence?: {
    supported_count: number;
    elements: { tag: string; id: string | null; example: string }[];
    unsupported_count: number;
    unsupported_tags: string[];
  };
};

export function SnippetEvidence({ limits }: { limits: SnippetLimits }) {
  const evidence = limits.data_nosnippet_evidence;
  if (!evidence || (!evidence.supported_count && !evidence.unsupported_count)) return null;
  return (
    <div className="space-y-1 text-xs">
      {evidence.supported_count > 0 && (
        <div>
          <div>Unterstützte Markierungen ({evidence.supported_count})</div>
          <ul className="list-disc break-words pl-4">
            {evidence.elements.map(({ tag, id, example }, index) => (
              <li key={index}><code>{id ? `${tag}#${id}` : tag}</code>{example ? ` – ${example}` : ""}</li>
            ))}
          </ul>
        </div>
      )}
      {evidence.unsupported_count > 0 && (
        <div>Nicht unterstützte Markierungen ({evidence.unsupported_count}) auf {evidence.unsupported_tags.join(", ")}</div>
      )}
    </div>
  );
}
