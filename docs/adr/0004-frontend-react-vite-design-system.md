# ADR 0004: Frontend Architecture, Design Tokens, and Accessibility

## Status
Accepted

## Context
Groundwork's frontend must clearly distinguish AI-generated responses and questions from verbatim PDF source evidence, remain fast on both mobile and desktop, and meet WCAG 2.2 AA accessibility standards.

## Decision
Use React 18, TypeScript, Vite, Tailwind CSS with CSS custom property design tokens (`src/styles/tokens.css`), Radix-backed accessible primitives (`src/components/ui/`), and system/light/dark theme persistence. Typography pairs Geist Sans (UI), Geist Mono (timers and scores), and Source Serif 4 (source excerpts), with a dedicated amber evidence token reserved strictly for source citations and excerpts.

## Consequences
- Theme switches apply without flash via `/theme-init.js`, remaining compatible with strict Content-Security-Policy rules that disallow inline scripts.
- All interactive controls maintain >=44px touch targets and visible `:focus-visible` indicators.
- Heavy viewer/chart libraries (`react-pdf`, `recharts`) remain code-split until opened.
