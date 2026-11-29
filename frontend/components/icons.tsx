// One drawn icon set: 20px grid, 1.5 stroke, round caps. No emoji or glyph stand-ins.
import type { ReactNode } from "react";

const PATHS: Record<string, ReactNode> = {
  upload: (
    <>
      <path d="M10 13V4" />
      <path d="m6.5 7.5 3.5-3.5 3.5 3.5" />
      <path d="M4 13v2.5A1.5 1.5 0 0 0 5.5 17h9a1.5 1.5 0 0 0 1.5-1.5V13" />
    </>
  ),
  file: (
    <>
      <path d="M5.5 2.5h6l3.5 3.5v10.5a1 1 0 0 1-1 1h-8.5a1 1 0 0 1-1-1v-13a1 1 0 0 1 1-1Z" />
      <path d="M11.5 2.5V6H15" />
      <path d="M7.5 10h5M7.5 13h5" />
    </>
  ),
  table: (
    <>
      <rect x="3" y="4" width="14" height="12" rx="1.5" />
      <path d="M3 8.5h14M3 12.5h14M8 4v12" />
    </>
  ),
  check: <path d="m4.5 10.5 3.5 3.5 7.5-8" />,
  alert: (
    <>
      <path d="M10 3.5 17.5 16.5h-15L10 3.5Z" />
      <path d="M10 8.5v3.5M10 14.25v.01" />
    </>
  ),
  x: <path d="m5 5 10 10M15 5 5 15" />,
  send: (
    <>
      <path d="M10 16V4.5" />
      <path d="m5.5 9 4.5-4.5L14.5 9" />
    </>
  ),
  activity: <path d="M2.5 10h3l2-5.5 3.5 11 2-5.5h4.5" />,
  sources: (
    <>
      <path d="M5 3.5h10v13l-5-3.25L5 16.5v-13Z" />
    </>
  ),
  shield: (
    <>
      <path d="M10 2.75 16 5v4.75c0 3.5-2.4 5.9-6 7.5-3.6-1.6-6-4-6-7.5V5l6-2.25Z" />
      <path d="m7.25 9.75 2 2 3.5-3.75" />
    </>
  ),
  bolt: <path d="M11 2.5 4.5 11H10l-1 6.5L15.5 9H10l1-6.5Z" />,
  refresh: (
    <>
      <path d="M16 10a6 6 0 1 1-1.8-4.3" />
      <path d="M16 3.5v3.2h-3.2" />
    </>
  ),
  chevron: <path d="m6 8 4 4 4-4" />,
  pause: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M8.25 7.5v5M11.75 7.5v5" />
    </>
  ),
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}

/** The product mark: a survey benchmark, a ring with a registration cross. */
export function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <circle cx="14" cy="14" r="9.5" stroke="currentColor" strokeWidth="1.75" />
      <path d="M14 2v6M14 20v6M2 14h6M20 14h6" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
      <circle cx="14" cy="14" r="2.6" fill="var(--mark)" />
    </svg>
  );
}
