import React, { useState, useMemo } from 'react';
import { View, Text, TouchableOpacity, Modal, TextInput, FlatList, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

interface Option {
  label: string;
  value: string;
}

interface Props {
  label?: string;
  options: Option[];
  selectedValue: string;
  onSelect: (value: string) => void;
  placeholder?: string;
  testID?: string;
}

export const SearchableDropdown: React.FC<Props> = ({ label, options, selectedValue, onSelect, placeholder = '-- Select --', testID }) => {
  const [visible, setVisible] = useState(false);
  const [search, setSearch] = useState('');

  const filtered = useMemo(() => {
    if (!search.trim()) return options;
    const q = search.toLowerCase();
    return options.filter(o => o.label.toLowerCase().includes(q) || o.value.toLowerCase().includes(q));
  }, [options, search]);

  const selectedLabel = options.find(o => o.value === selectedValue)?.label || placeholder;

  return (
    <>
      {label && <Text style={styles.label}>{label}</Text>}
      <TouchableOpacity
        style={styles.trigger}
        onPress={() => { setSearch(''); setVisible(true); }}
        testID={testID}
      >
        <Text style={[styles.triggerText, !selectedValue && { color: '#999' }]} numberOfLines={1}>
          {selectedLabel}
        </Text>
        <Ionicons name="chevron-down" size={18} color="#666" />
      </TouchableOpacity>

      <Modal visible={visible} transparent animationType="slide">
        <View style={styles.overlay}>
          <View style={styles.modal}>
            <View style={styles.header}>
              <Text style={styles.headerTitle}>{label || 'Select'}</Text>
              <TouchableOpacity onPress={() => setVisible(false)}>
                <Ionicons name="close" size={24} color="#333" />
              </TouchableOpacity>
            </View>

            <View style={styles.searchBox}>
              <Ionicons name="search" size={18} color="#999" />
              <TextInput
                style={styles.searchInput}
                placeholder="Search..."
                placeholderTextColor="#999"
                value={search}
                onChangeText={setSearch}
                autoFocus
              />
              {search.length > 0 && (
                <TouchableOpacity onPress={() => setSearch('')}>
                  <Ionicons name="close-circle" size={18} color="#ccc" />
                </TouchableOpacity>
              )}
            </View>

            <FlatList
              data={filtered}
              keyExtractor={(item) => item.value}
              style={styles.list}
              renderItem={({ item }) => (
                <TouchableOpacity
                  style={[styles.item, item.value === selectedValue && styles.itemActive]}
                  onPress={() => { onSelect(item.value); setVisible(false); }}
                  testID={testID ? `${testID}-option-${item.value}` : undefined}
                >
                  <Text style={[styles.itemText, item.value === selectedValue && styles.itemTextActive]} numberOfLines={1}>
                    {item.label}
                  </Text>
                  {item.value === selectedValue && (
                    <Ionicons name="checkmark-circle" size={20} color="#7C3AED" />
                  )}
                </TouchableOpacity>
              )}
              ListEmptyComponent={
                <Text style={styles.empty}>No results for "{search}"</Text>
              }
            />

            {selectedValue ? (
              <TouchableOpacity style={styles.clearBtn} onPress={() => { onSelect(''); setVisible(false); }}>
                <Text style={styles.clearText}>Clear Selection</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        </View>
      </Modal>
    </>
  );
};

const styles = StyleSheet.create({
  label: { fontSize: 14, fontWeight: '600', color: '#333', marginBottom: 6, marginTop: 12 },
  trigger: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    borderWidth: 2, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff',
    paddingHorizontal: 14, paddingVertical: 13, marginBottom: 4,
  },
  triggerText: { fontSize: 14, color: '#111', flex: 1, marginRight: 8 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  modal: {
    backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20,
    maxHeight: '75%', paddingBottom: 20,
  },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8,
  },
  headerTitle: { fontSize: 17, fontWeight: '700', color: '#111' },
  searchBox: {
    flexDirection: 'row', alignItems: 'center', marginHorizontal: 16,
    backgroundColor: '#f5f5f5', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, marginBottom: 8,
  },
  searchInput: { flex: 1, fontSize: 14, color: '#111', marginLeft: 8, padding: 0 },
  list: { maxHeight: 350 },
  item: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 20, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: '#f0f0f0',
  },
  itemActive: { backgroundColor: '#F3E8FF' },
  itemText: { fontSize: 14, color: '#333', flex: 1, marginRight: 8 },
  itemTextActive: { color: '#7C3AED', fontWeight: '600' },
  empty: { textAlign: 'center', padding: 20, color: '#999', fontSize: 14 },
  clearBtn: { alignItems: 'center', paddingVertical: 12, marginTop: 4 },
  clearText: { fontSize: 13, color: '#ef4444', fontWeight: '500' },
});
