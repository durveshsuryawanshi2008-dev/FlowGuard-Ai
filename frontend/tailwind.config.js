/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        navy: {
          950: '#040814',
          900: '#070d1f',
          850: '#0b1428',
          800: '#0f1b33',
          750: '#15223d',
          700: '#1d2e50',
        },
      },
    },
  },
  plugins: [],
};
