/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: {
          50: '#eff6ef',
          100: '#e0eee2',
          200: '#c7dfcc',
          300: '#a5c9ad',
          400: '#7eaa8b',
          500: '#568b6e',
          600: '#3e765c',
          700: '#2f604b',
          800: '#214f40',
          900: '#173f36',
        },
        ethiopian: {
          green: '#078930',
          yellow: '#FCDD09',
          red: '#DA121A',
        }
      }
    }
  },
  plugins: [],
}
