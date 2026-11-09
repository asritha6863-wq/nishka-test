import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';

interface Tpl { route_id: string; name: string; summary: string }

/** pt.479 — "Direct to HR" + saved route templates; value is route_id or 'direct'. */
export const RoutePicker: React.FC<{ value: string; onChange: (routeId: string, summary: string) => void; onManage?: () => void }> = ({ value, onChange, onManage }) => {
  const [routes, setRoutes] = useState<Tpl[]>([]);
  useEffect(() => { api.get('/form-routes').then((r) => setRoutes(r.data.routes || [])).catch(() => setRoutes([])); }, []);
  const all: Tpl[] = [{ route_id: 'direct', name: 'Direct to HR', summary: 'No approval step — HR sees the filled form straight away' }, ...routes];
  return (
    <View testID="route-picker">
      {all.map((r) => {
        const on = value === r.route_id;
        return (
          <TouchableOpacity key={r.route_id} style={[st.opt, on && st.optOn]} onPress={() => onChange(r.route_id, r.summary)} testID={`route-option-${r.route_id}`}>
            <Ionicons name={on ? 'radio-button-on' : 'radio-button-off'} size={18} color={on ? Colors.primary : Colors.textSecondary} />
            <View style={{ flex: 1 }}>
              <Text style={[st.name, on && { color: Colors.primary }]}>{r.name}</Text>
              <Text style={st.sum}>{r.summary}</Text>
            </View>
          </TouchableOpacity>
        );
      })}
      {onManage && (
        <TouchableOpacity onPress={onManage} style={st.manage} testID="route-manage-link">
          <Ionicons name="git-branch-outline" size={14} color={Colors.primary} /><Text style={st.manageTxt}>Build or edit routes</Text>
        </TouchableOpacity>
      )}
    </View>
  );
};

const st = StyleSheet.create({
  opt: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, marginTop: 8 },
  optOn: { borderColor: Colors.primary, backgroundColor: Colors.primary + '0D' },
  name: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  sum: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  manage: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10 },
  manageTxt: { color: Colors.primary, fontWeight: '600', fontSize: 13 },
});
