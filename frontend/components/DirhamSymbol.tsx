import React from 'react';
import Svg, { Path, G } from 'react-native-svg';
import { View, StyleSheet } from 'react-native';

interface DirhamSymbolProps {
  size?: number;
  color?: string;
  style?: any;
}

// UAE Dirham Currency Symbol - Based on official Central Bank design
// A stylized "D" with two horizontal lines inspired by UAE flag colors
export const DirhamSymbol: React.FC<DirhamSymbolProps> = ({ 
  size = 16, 
  color = '#D4AF37',
  style 
}) => {
  return (
    <View style={[{ width: size, height: size }, style]}>
      <Svg width={size} height={size} viewBox="0 0 100 100">
        <G>
          {/* Main D shape */}
          <Path
            d="M20 15 L20 85 L50 85 C75 85 90 70 90 50 C90 30 75 15 50 15 L20 15 Z M35 30 L50 30 C65 30 75 38 75 50 C75 62 65 70 50 70 L35 70 L35 30 Z"
            fill={color}
          />
          {/* Top horizontal line */}
          <Path
            d="M10 25 L55 25 L55 32 L10 32 Z"
            fill={color}
          />
          {/* Bottom horizontal line */}
          <Path
            d="M10 68 L55 68 L55 75 L10 75 Z"
            fill={color}
          />
        </G>
      </Svg>
    </View>
  );
};

// Inline Dirham text component for use in text strings
export const DirhamText: React.FC<{ size?: number; color?: string }> = ({ 
  size = 14, 
  color = '#D4AF37' 
}) => {
  return (
    <View style={styles.inlineContainer}>
      <DirhamSymbol size={size} color={color} />
    </View>
  );
};

const styles = StyleSheet.create({
  inlineContainer: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
});

export default DirhamSymbol;
