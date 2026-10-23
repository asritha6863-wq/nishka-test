import { useCallback, useState } from 'react';

// Caps Lock state from the last key event (web / desktop keyboards only — phones have no Caps Lock).
export function useCapsLock() {
  const [capsOn, setCapsOn] = useState(false);
  const onKeyPress = useCallback((e: any) => {
    const ev = e?.nativeEvent && typeof e.nativeEvent.getModifierState === 'function' ? e.nativeEvent : e;
    if (ev && typeof ev.getModifierState === 'function') setCapsOn(!!ev.getModifierState('CapsLock'));
  }, []);
  const onBlur = useCallback(() => setCapsOn(false), []);
  return { capsOn, onKeyPress, onBlur };
}
