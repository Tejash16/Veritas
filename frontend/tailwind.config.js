import colors from 'tailwindcss/colors';
import forms from '@tailwindcss/forms';

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      // Semantic tokens for the DocRack theme: deep-green brand, lime accent,
      // warm stone neutrals with a cream 50. Raw hexes for chart.js live in
      // src/theme/chartColors.js — keep the two in sync.
      colors: {
        brand: {
          50: '#eef6f1',
          100: '#d9ebe1',
          200: '#b5d7c5',
          300: '#8abda3',
          400: '#5aa07e',
          500: '#38845f',
          600: '#256b4a',
          700: '#1b5539',
          800: '#124530',
          900: '#0d3b2e',
          950: '#07251d',
        },
        accent: {
          50: '#f8fce8',
          100: '#eff9c8',
          200: '#def39a',
          300: '#cdec66',
          400: '#b5e942',
          500: '#9ed322',
          600: '#7ca815',
          700: '#5d7f12',
          800: '#4a6414',
          900: '#3e5416',
          950: '#202e07',
        },
        gray: { ...colors.stone, 50: '#faf9f5' },
        success: colors.emerald,
        warning: colors.amber,
        error: colors.red,
        info: colors.sky,
      },
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'Roboto',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
      },
      borderRadius: {
        card: '0.75rem',
      },
      boxShadow: {
        card: '0 1px 2px 0 rgb(0 0 0 / 0.05)',
        modal: '0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1)',
      },
    },
  },
  plugins: [forms],
};
