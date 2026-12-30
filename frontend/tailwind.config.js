/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#E5E1CE',
        'cream-soft': '#EDEADF',
        'cream-deep': '#D8D3BC',
        charcoal: '#2D2B28',
        'charcoal-deep': '#1F1D1B',
        'charcoal-card': '#292724',
        rust: '#C24800',
        'rust-bright': '#F06418',
      },
      fontFamily: {
        sans: ['DM Sans', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        display: ['Archivo Black', 'Syne', 'Impact', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
