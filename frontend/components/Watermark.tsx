import React from 'react';
import { View, Image, StyleSheet, Dimensions } from 'react-native';

const { width, height } = Dimensions.get('window');

const LOGO_URL = 'https://static.prod-images.emergentagent.com/jobs/ad7d127f-61b2-44cb-83dc-c1a69c0808ed/images/6f20e9035025f77bda4fc6860180523c062cd5111dc6c3519ec0e4020e167f7b.png';

export const Watermark = () => {
  return (
    <View style={styles.watermarkContainer} pointerEvents="none">
      <Image 
        source={{ uri: LOGO_URL }}
        style={styles.watermarkImage}
        resizeMode="contain"
      />
    </View>
  );
};

const styles = StyleSheet.create({
  watermarkContainer: {
    position: 'absolute',
    bottom: 80,
    right: 20,
    zIndex: -1,
    opacity: 0.08,
  },
  watermarkImage: {
    width: 120,
    height: 120,
  },
});

export default Watermark;
