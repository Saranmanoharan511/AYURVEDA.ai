/** @type {import('tailwindcss').Config} */
const colors = require('tailwindcss/colors');

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Primary brand: deep teal (clinical, calm, ayurvedic)
        blue: colors.teal,
        // Warm neutral base instead of cold gray
        gray: colors.stone,
        // Unify purple accents under violet
        purple: colors.violet,
      },
      fontFamily: {
        sans: ['Inter Variable', 'Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      fontSize: {
        // ~20% smaller type scale for denser clinical UI
        xs: ['0.625rem', { lineHeight: '1.4' }],
        sm: ['0.7rem', { lineHeight: '1.45' }],
        base: ['0.75rem', { lineHeight: '1.5' }],
        lg: ['0.9rem', { lineHeight: '1.5' }],
        xl: ['1rem', { lineHeight: '1.5' }],
        '2xl': ['1.2rem', { lineHeight: '1.4' }],
        '3xl': ['1.5rem', { lineHeight: '1.35' }],
        '4xl': ['1.8rem', { lineHeight: '1.3' }],
        '5xl': ['2.4rem', { lineHeight: '1.2' }],
      },
      borderRadius: {
        lg: '0.375rem',   // 6px - was 8px
        xl: '0.5rem',    // 8px - was 12px
        '2xl': '0.625rem', // 10px - was 16px
        '3xl': '0.875rem', // 14px - was 24px
      },
      boxShadow: {
        // softer, flatter elevation
        md: '0 1px 2px 0 rgb(0 0 0 / 0.05)',
        lg: '0 2px 6px -1px rgb(0 0 0 / 0.06), 0 1px 2px -1px rgb(0 0 0 / 0.04)',
        xl: '0 4px 12px -2px rgb(0 0 0 / 0.08), 0 2px 4px -2px rgb(0 0 0 / 0.04)',
      },
    },
  },
  plugins: [],
}
