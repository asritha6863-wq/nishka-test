/** The tile look (Home, module pages): pink gradient header, white tiles with a line icon on a pink square, soft pink page. */
export const UI = {
  header: '#EF3E7E',        // pink header (solid colour; TopBar draws it as a gradient to headerEnd)
  headerEnd: '#F76FA0',
  headerText: '#FFFFFF',
  headerSub: 'rgba(255,255,255,0.85)',
  pillBorder: 'rgba(255,255,255,0.55)',
  page: '#FDF3F6',          // page background
  tile: '#FFFFFF',
  tileBorder: '#F6DDE5',
  iconBox: '#FDE6EE',       // the square behind a tile icon
  gold: '#C9703F',          // tile icons
  ink: '#3B2A30',           // tile labels, titles
  muted: '#9A8A90',
  accent: '#EF3E7E',        // badges, primary buttons
  maxWidth: 760,            // content column on wide screens
  wideWidth: 1240,          // wide Home: tiles + right-hand column
  pageWidth: 1100,          // screens inside a module: header and content column on wide screens
  sideWidth: 250,           // wide Home: right-hand column
};
export default UI;
