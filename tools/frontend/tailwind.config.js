/** Configuración original de NexusPro (antes estaba inline con el CDN de Tailwind). */
module.exports = {
  content: ['../../app/src/templates/**/*.html'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        canvas: { light: '#F7F3EE', dark: '#121316' },
        surface: { light: '#FFFFFF', dark: '#1E1F24' },
        borderBase: { light: '#1A1A1A', dark: '#2E3038' },
        periwinkle: { DEFAULT: '#8EBAFF', hover: '#7AA7F5', dark: '#9BBFFF' },
        ink: { primary: '#111111', secondary: '#5A5A5A', lightPrimary: '#F7F3EE', lightSecondary: '#8E929E' }
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans"', '"Outfit"', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', 'Inter', 'sans-serif'],
      },
      borderRadius: { card: '16px' }
    }
  }
};
