import type { ReactNode } from 'react';
import { Lightbulb } from 'lucide-react';

/**
 * Two editions are built from this one source tree:
 *   detailed  — every table, plot and step (default)
 *   abstract  — same modules and flow, only the tables / plots needed to make the decisions
 * The edition is fixed at build time:  VITE_EDITION=abstract npm run build
 * (frontend/.env holds the value used by each distributed copy).
 */
export const EDITION: 'detailed' | 'abstract' =
  (import.meta.env.VITE_EDITION as string) === 'abstract' ? 'abstract' : 'detailed';
export const ABSTRACT = EDITION === 'abstract';
export const EDITION_NAME = ABSTRACT ? 'Abstract Edition' : 'Detailed Edition';

/** Material studied by the project; appears in every module title. */
export const MATERIAL = 'Resin-Coated Sand (RCS)';
export const PROJECT_TITLE = 'Tera26 RCS Material Project';
/** "Data Standardization" → "Data Standardization of Resin-Coated Sand (RCS)". */
export const ofMaterial = (module: string) => `${module} of ${MATERIAL}`;

/** Renders its children only in the Detailed Edition. */
export function Detail({ children }: { children: ReactNode }) {
  return ABSTRACT ? null : <>{children}</>;
}
/** Renders its children only in the Abstract Edition. */
export function AbstractOnly({ children }: { children: ReactNode }) {
  return ABSTRACT ? <>{children}</> : null;
}

/** "Example: …" line shown under an input field: how to fill it in. */
export function Example({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={'text-xs text-emerald-800 dark:text-emerald-300 mt-1 flex items-start gap-1 ' + (className ?? '')}>
      <Lightbulb size={13} className="shrink-0 mt-0.5"/>
      <span><b>Example:</b> {children}</span>
    </div>
  );
}
