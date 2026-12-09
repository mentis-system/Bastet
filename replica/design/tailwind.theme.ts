// Tailwind v3 theme mapping for Bastet tokens (replica/design/tokens.css).
// Components use semantic classes (bg-surface, text-muted...), never raw hex.
// Dark is the default (:root); light via [data-theme="light"] in tokens.css —
// when Tailwind's darkMode:'class' is used, map class to the same attribute.
import type { Config } from 'tailwindcss';

export const tokensTheme = {
  colors: {
    bg: 'var(--color-bg)',
    surface: 'var(--color-surface)',
    'surface-2': 'var(--color-surface-2)',
    border: 'var(--color-border)',
    'border-input': 'var(--color-border-input)',
    text: 'var(--color-text)',
    'text-muted': 'var(--color-text-muted)',
    accent: 'var(--color-accent)',
    'accent-strong': 'var(--color-accent-strong)',
    'on-accent': 'var(--color-on-accent)',
    danger: 'var(--color-danger)',
    success: 'var(--color-success)',
    warning: 'var(--color-warning)',
    'focus-ring': 'var(--color-focus-ring)',
  },
  fontFamily: {
    sans: ['var(--font-sans)'],
    mono: ['var(--font-mono)'],
  },
  fontSize: {
    xs: ['12px', { lineHeight: '16px', fontWeight: '500' }],
    sm: ['14px', { lineHeight: '20px', fontWeight: '400' }],
    base: ['16px', { lineHeight: '24px', fontWeight: '400' }],
    lg: ['20px', { lineHeight: '28px', fontWeight: '600' }],
    xl: ['28px', { lineHeight: '34px', fontWeight: '700' }],
    display: ['40px', { lineHeight: '44px', fontWeight: '700' }],
  },
  spacing: { '1': 'var(--space-1)', '2': 'var(--space-2)', '3': 'var(--space-3)', '4': 'var(--space-4)', '6': 'var(--space-6)', '8': 'var(--space-8)', '12': 'var(--space-12)', '16': 'var(--space-16)' },
  borderRadius: { sm: 'var(--radius-sm)', md: 'var(--radius-md)', lg: 'var(--radius-lg)', pill: 'var(--radius-pill)' },
  boxShadow: { card: 'var(--shadow-card)', pop: 'var(--shadow-pop)' },
  transitionDuration: { fast: 'var(--motion-fast)', base: 'var(--motion-base)' },
} satisfies Config['theme'];
