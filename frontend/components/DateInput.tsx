import React, { useEffect, useState } from 'react';
import { TextInput } from 'react-native';
import { isoToDisplayDate, ddmmyyyyToISO } from '../utils/dateFormat';

/**
 * Masked date input — the user always sees / types DD/MM/YYYY (UAE standard),
 * while the parent stores an ISO `YYYY-MM-DD` string (what the backend expects).
 * Auto-inserts the `/` separators as digits are typed.
 */
interface Props {
  value?: string | null;            // ISO YYYY-MM-DD (or '')
  onChangeISO: (iso: string) => void;
  placeholder?: string;
  placeholderTextColor?: string;
  style?: any;
  testID?: string;
  editable?: boolean;
}

export const DateInput: React.FC<Props> = ({
  value, onChangeISO, placeholder = 'DD/MM/YYYY', placeholderTextColor, style, testID, editable = true,
}) => {
  const [text, setText] = useState<string>(() => isoToDisplayDate(value || ''));

  // Keep the visible DD/MM/YYYY in sync when the ISO value changes externally
  // (e.g. async-loaded defaults). Skip while it already represents the value
  // the user is typing, so we never clobber mid-entry.
  useEffect(() => {
    const iso = value || '';
    if (ddmmyyyyToISO(text) !== iso) setText(isoToDisplayDate(iso));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  const handleChange = (raw: string) => {
    const digits = raw.replace(/\D/g, '').slice(0, 8);
    let masked = digits;
    if (digits.length > 4) masked = `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
    else if (digits.length > 2) masked = `${digits.slice(0, 2)}/${digits.slice(2)}`;
    setText(masked);
    onChangeISO(masked.length === 10 ? (ddmmyyyyToISO(masked) || '') : '');
  };

  return (
    <TextInput
      style={style}
      value={text}
      onChangeText={handleChange}
      placeholder={placeholder}
      placeholderTextColor={placeholderTextColor}
      keyboardType="numeric"
      maxLength={10}
      editable={editable}
      data-testid={testID}
      testID={testID}
    />
  );
};

export default DateInput;
