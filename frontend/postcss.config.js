module.exports = {
  plugins: [
    require('autoprefixer')({
      overrideBrowserslist: ['>= 90%', 'last 2 versions', 'not dead'],
      grid: true,
    }),
    require('cssnano')({
      preset: 'default',
      discardComments: {
        removeAll: true,
      },
      minifyFontValues: true,
      minifySelectors: true,
    }),
  ],
};
