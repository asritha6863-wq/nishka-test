/**
 * Nishka Jewellery Brand Colors
 * Official Brand Guidelines Colors
 * 
 * PRIMARY PALETTE:
 * - Kobi Pink: #D98CA0 (RGB: 217, 140, 160)
 * - Whisper White: #F8F3F3 (RGB: 248, 243, 243)
 * - Royal Heath: #C04365 (RGB: 192, 67, 101)
 * 
 * SECONDARY PALETTE:
 * - Deep Plum: #36121B (RGB: 54, 18, 27)
 * - Dusty Lavender: #967E84 (RGB: 150, 126, 132)
 * - Classic Rose: #F3C3D0 (RGB: 243, 195, 208)
 */

export const Colors = {
  // Primary Nishka Brand Colors (from Brand Book)
  primary: '#C04365',           // Royal Heath - Main brand color
  primaryLight: '#D98CA0',      // Kobi Pink - Lighter accent
  primaryLighter: '#F3C3D0',    // Classic Rose - Very light accent
  primaryDark: '#36121B',       // Deep Plum - Dark accent
  
  // Background Colors - LIGHT THEME (Brand compliant)
  background: '#F6F1F0',        // page background (same as the tile look, constants/ui.ts)
  cardBackground: '#FFFFFF',    // Pure white - Cards
  border: '#EADCDC',            // quiet card borders (same as the tile look; Classic Rose stays as classicRose / primaryLighter)
  
  // Secondary Brand Colors
  dustyLavender: '#967E84',     // Dusty Lavender - Secondary accent
  classicRose: '#F3C3D0',       // Classic Rose - Light accent
  deepPlum: '#36121B',          // Deep Plum - Dark text/accent
  kobiPink: '#D98CA0',          // Kobi Pink - Mid-tone accent
  whisperWhite: '#F8F3F3',      // Whisper White - Background
  royalHeath: '#C04365',        // Royal Heath - Primary
  
  // Accent Colors (keeping functional colors)
  gold: '#D98CA0',              // Using Kobi Pink for gold accents
  success: '#4CAF50',           // Green - Success states
  warning: '#FF9800',           // Orange - Warning states
  error: '#F44336',             // Red - Error states
  info: '#2196F3',              // Blue - Info states
  
  // Text Colors (Brand compliant)
  textPrimary: '#36121B',       // Deep Plum - Main text
  textSecondary: '#967E84',     // Dusty Lavender - Secondary text
  textDisabled: '#D98CA0',      // Kobi Pink faded - Disabled text
  
  // Status Colors
  approved: '#4CAF50',
  pending: '#FF9800',
  rejected: '#F44336',
  draft: '#967E84',             // Dusty Lavender for draft
  
  // Transparency
  overlay: 'rgba(54, 18, 27, 0.3)', // Deep Plum overlay
  
  // Pure Colors
  white: '#FFFFFF',
  black: '#000000',
  
  // Tab bar specific
  tabBarBackground: '#FFFFFF',
  tabBarBorder: '#EADCDC',
};

// Legacy compatibility (gradually replace with Colors object)
export default Colors;