/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ivory: '#FAF9F6',
        sovereign: {
          50: '#FBF8F1',
          100: '#F4EBD6',
          500: '#B48A3E',
          600: '#9A722C',
          700: '#7D5B20',
        },
        emeraldgov: {
          50: '#ECFDF5',
          600: '#0D9488',
          700: '#0F766E',
          800: '#115E59',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      }
    },
  },
  plugins: [],
};
