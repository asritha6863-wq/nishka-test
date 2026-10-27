/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Manrope', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      colors: {
        ink: { DEFAULT: '#1E1B2E', 2: '#2A2740', 3: '#3A3653' },
        paper: { DEFAULT: '#F6F2EE', 2: '#EFE9E3' },
        brand: { DEFAULT: '#C04365', deep: '#8B1A3A', soft: '#F8E8EC' },
        moss: { DEFAULT: '#1B7F5C', soft: '#E3F4EC' },
        amber: { DEFAULT: '#B7791F', soft: '#FBF1DC' },
        rust: { DEFAULT: '#B42318', soft: '#FDECEA' },
        sky: { DEFAULT: '#0F6E9E', soft: '#E4F1F8' },
      },
      boxShadow: { card: '0 1px 2px rgba(30,27,46,.06), 0 8px 24px -12px rgba(30,27,46,.18)' },
    },
  },
  plugins: [],
};
