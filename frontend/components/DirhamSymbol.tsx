import React from 'react';
import { Image } from 'react-native';

// The ONE official UAE Dirham sign (assets/images/dirham.png, built from static/img/dirham_official.png).
export const DIRHAM_ICON = require('../assets/images/dirham.png');
// Glyph width / height (trimmed to the ink)
export const DIRHAM_ASPECT = 1.153;
// pt.488 — sign height as a fraction of the font size: a touch taller than the digits (0.71) so it never reads smaller
export const DIGIT_HEIGHT = 0.78;

export const dirhamHeight = (fontSize: number) => Math.round(fontSize * DIGIT_HEIGHT * 10) / 10;

interface DirhamSymbolProps {
  size?: number;   // font size of the number next to the sign
  style?: any;
  color?: string;
}

export const DirhamSymbol: React.FC<DirhamSymbolProps> = ({ size = 16, style, color = '#000000' }) => {
  const h = dirhamHeight(size);
  return (
    <Image
      source={DIRHAM_ICON}
      style={[{ width: h * DIRHAM_ASPECT, height: h, tintColor: color, resizeMode: 'contain' }, style]}
    />
  );
};

export default DirhamSymbol;
