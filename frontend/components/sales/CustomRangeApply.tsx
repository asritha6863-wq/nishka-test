// pt.525 — Apply button for the Sales custom date range: both dates are picked first, the dashboard loads once.
import React from 'react';
import { Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export const CustomRangeApply: React.FC<{ dirty: boolean; invalid: boolean; onApply: () => void }> = ({ dirty, invalid, onApply }) => {
  if (!dirty) return null;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 10, marginHorizontal: 16, marginBottom: 8 }} testID="custom-range-apply-row">
      <Text style={{ flex: 1, fontSize: 11, color: invalid ? '#B91C1C' : '#6B7280' }} testID="custom-range-hint">
        {invalid ? '"From" must be on or before "To"' : 'Pick both dates, then tap Apply'}
      </Text>
      <TouchableOpacity
        onPress={onApply}
        disabled={invalid}
        style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: invalid ? '#D1D5DB' : '#C04365', paddingHorizontal: 18, paddingVertical: 9, borderRadius: 18 }}
        testID="custom-range-apply-btn"
      >
        <Ionicons name="checkmark" size={14} color="#fff" />
        <Text style={{ color: '#fff', fontWeight: '800', fontSize: 13 }}>Apply</Text>
      </TouchableOpacity>
    </View>
  );
};

export default CustomRangeApply;
