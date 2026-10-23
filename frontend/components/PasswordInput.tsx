import React, { useState } from 'react';
import { View, TextInput, TouchableOpacity, StyleSheet, TextInputProps } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Colors } from '../constants/Colors';
import { CapsLockHint } from './CapsLockHint';
import { useCapsLock } from '../hooks/useCapsLock';

type Props = TextInputProps & { testID: string };

// Password field with an eye toggle + Caps Lock hint; never auto-capitalises or auto-corrects what is typed.
export const PasswordInput = ({ testID, style, onBlur, ...rest }: Props) => {
  const [show, setShow] = useState(false);
  const caps = useCapsLock();
  return (
    <View>
      <View style={styles.wrap}>
        <TextInput
          {...rest}
          style={[styles.input, style]}
          secureTextEntry={!show}
          autoCapitalize="none"
          autoCorrect={false}
          spellCheck={false}
          textContentType="password"
          placeholderTextColor={Colors.textDisabled}
          onKeyPress={caps.onKeyPress}
          onBlur={(e) => { caps.onBlur(); onBlur?.(e); }}
          testID={testID}
          data-testid={testID}
        />
        <TouchableOpacity
          onPress={() => setShow((v) => !v)}
          style={styles.eye}
          accessibilityLabel={show ? 'Hide password' : 'Show password'}
          testID={`${testID}-toggle`}
          data-testid={`${testID}-toggle`}
        >
          <Ionicons name={show ? 'eye-off-outline' : 'eye-outline'} size={22} color={Colors.textSecondary} />
        </TouchableOpacity>
      </View>
      <CapsLockHint on={caps.capsOn} testID={`${testID}-capslock`} />
    </View>
  );
};

const styles = StyleSheet.create({
  wrap: { position: 'relative', justifyContent: 'center' },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, paddingRight: 48, fontSize: 16, color: Colors.textPrimary },
  eye: { position: 'absolute', right: 12, padding: 4 },
});
