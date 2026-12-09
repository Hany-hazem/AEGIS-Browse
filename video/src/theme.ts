import {staticFile} from 'remotion';

// AEGIS brand palette (from the dashboard's dark theme)
export const C = {
  bg: '#061a20',
  bg2: '#0a2530',
  card: '#0e2f3c',
  cardBorder: '#1d4a5c',
  teal: '#2dd4bf',
  tealLight: '#5eead4',
  text: '#eef6f7',
  muted: '#9fc3cc',
  green: '#4ade80',
  yellow: '#fbd38d',
  amber: '#f59e0b',
  red: '#f87171',
};

export const FONT = "'IBM Plex Sans', 'IBM Plex Sans Arabic', sans-serif";
export const FONT_AR = "'IBM Plex Sans Arabic', 'IBM Plex Sans', sans-serif";
export const MONO = "'IBM Plex Mono', monospace";

// Bundle the dashboard's own fonts (public/fonts) so renders need no network fonts.
export const fontCss = `
@font-face { font-family: 'IBM Plex Sans'; src: url('${staticFile('fonts/ibm-plex-sans-latin-400-normal.woff2')}') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'IBM Plex Sans'; src: url('${staticFile('fonts/ibm-plex-sans-latin-500-normal.woff2')}') format('woff2'); font-weight: 500; font-display: block; }
@font-face { font-family: 'IBM Plex Sans'; src: url('${staticFile('fonts/ibm-plex-sans-latin-600-normal.woff2')}') format('woff2'); font-weight: 600; font-display: block; }
@font-face { font-family: 'IBM Plex Sans Arabic'; src: url('${staticFile('fonts/ibm-plex-sans-arabic-arabic-400-normal.woff2')}') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'IBM Plex Sans Arabic'; src: url('${staticFile('fonts/ibm-plex-sans-arabic-arabic-500-normal.woff2')}') format('woff2'); font-weight: 500; font-display: block; }
@font-face { font-family: 'IBM Plex Sans Arabic'; src: url('${staticFile('fonts/ibm-plex-sans-arabic-arabic-600-normal.woff2')}') format('woff2'); font-weight: 600; font-display: block; }
@font-face { font-family: 'IBM Plex Sans Arabic'; src: url('${staticFile('fonts/ibm-plex-sans-arabic-latin-400-normal.woff2')}') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'IBM Plex Mono'; src: url('${staticFile('fonts/ibm-plex-mono-latin-400-normal.woff2')}') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'IBM Plex Mono'; src: url('${staticFile('fonts/ibm-plex-mono-latin-500-normal.woff2')}') format('woff2'); font-weight: 500; font-display: block; }
`;
