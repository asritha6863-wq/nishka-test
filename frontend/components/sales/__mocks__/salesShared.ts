// Manual mock so breakdownConfig can be unit-tested in a plain Node env without
// pulling React Native / SVG / image assets. `formatNum` mirrors the real
// implementation in ../salesShared.tsx exactly.
export function formatNum(n: number) {
  if (!n && n !== 0) return '0';
  if (Math.abs(n) >= 1000000) return (n / 1000000).toFixed(2) + 'M';
  if (Math.abs(n) >= 1000) return (n / 1000).toFixed(1) + 'K';
  return n.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

// Render-only exports are unused by breakdownConfig; stub them to satisfy imports.
export const DhValue = () => null;
export const SummaryCard = () => null;
export const DrillModalHeader = () => null;
export const MiniSparkline = () => null;
