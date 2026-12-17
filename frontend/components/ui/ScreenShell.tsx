/** The page frame for screens inside a module: dark header (title, optional line under it, Back / Home), warm page background,
 *  and a centred column whose first card sits over the header's lower edge. The header scrolls with the page. */
import React from 'react';
import { View, ScrollView, RefreshControl, StyleSheet } from 'react-native';
import { TopBar } from './TopBar';
import UI from '../../constants/ui';
import { useFullPage } from './pageFrame';

type Props = {
  title: string; sub?: string; children: React.ReactNode; refreshing?: boolean; onRefresh?: () => void;
  width?: number;   // column width on wide screens (default 900)
  pad?: number;     // side padding of the column (0 when the screen's cards bring their own margins)
  right?: React.ReactNode; testID?: string;
};

export function ScreenShell({ title, sub, children, refreshing, onRefresh, width = 900, pad = 16, right, testID }: Props) {
  useFullPage();   // it centres its own column under a full-width header
  return (
    <View style={s.page} testID={testID}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 60 }} showsVerticalScrollIndicator={false}
        refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={UI.accent} colors={[UI.accent]} /> : undefined}>
        <TopBar title={title} sub={sub} right={right} />
        <View style={[s.body, { paddingHorizontal: pad }]}>
          <View style={[s.col, { maxWidth: width }]}>{children}</View>
        </View>
      </ScrollView>
    </View>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: UI.page },
  body: { marginTop: -30 },
  col: { width: '100%', alignSelf: 'center' },
});
