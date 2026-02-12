import React from 'react';
import { View, Image, StyleSheet } from 'react-native';

interface DirhamSymbolProps {
  size?: number;
  color?: string;
  style?: any;
}

// UAE Dirham Currency Symbol - Official Logo
export const DirhamSymbol: React.FC<DirhamSymbolProps> = ({ 
  size = 16, 
  color = '#D4AF37',
  style 
}) => {
  return (
    <Image
      source={require('../assets/images/dirham-symbol.png')}
      style={[
        { 
          width: size, 
          height: size,
          tintColor: color,
        },
        style
      ]}
      resizeMode="contain"
    />
  );
};

export default DirhamSymbol;
