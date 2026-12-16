import React from 'react';
import { Platform, StyleSheet } from 'react-native';
import { DateInput } from './DateInput';

/** A date box that opens a calendar on the web (the browser's date picker) and keeps the typed DD/MM/YYYY box on phones.
 *  The value is always ISO YYYY-MM-DD (or ''). */
export function DateField({ value, onChange, style, testID, min, max, placeholder }: {
  value: string; onChange: (iso: string) => void; style?: any; testID?: string; min?: string; max?: string; placeholder?: string;
}) {
  if (Platform.OS === 'web') {
    const flat = StyleSheet.flatten(style) || {};
    return React.createElement('input', {
      type: 'date', value: value || '', min, max, 'data-testid': testID, 'aria-label': placeholder || 'Date',
      onChange: (e: any) => onChange(e.target.value || ''),
      style: {
        fontFamily: 'inherit', fontSize: 14, color: flat.color || '#2A0E15', backgroundColor: flat.backgroundColor || '#fff',
        border: `1px solid ${flat.borderColor || '#e6dcdf'}`, borderRadius: flat.borderRadius ?? 8, padding: '8px 10px', minHeight: 40,
        width: typeof flat.width === 'number' ? Math.max(flat.width, 150) : flat.width || 150, boxSizing: 'border-box', cursor: 'pointer',
      },
    });
  }
  return <DateInput value={value} onChangeISO={onChange} style={style} testID={testID} placeholder={placeholder || 'DD/MM/YYYY'} />;
}

export default DateField;
