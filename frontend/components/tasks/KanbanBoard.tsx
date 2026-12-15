import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Modal, PanResponder, Platform, useWindowDimensions } from 'react-native';
import Colors from '../../constants/Colors';
import { Board, Task, TaskStatus, tasksApi, STATUS_COLOR, STATUS_LABEL, errText } from '../../services/tasksApi';
import { TaskCard } from './TaskCard';

/** Kanban: To Do · In Progress · In Review · Done (last 14 days). Wide screens: drag a card to another column.
 *  Every size: the "Move" button on a card. Only the moves the server allows this person are offered / accepted. */
const COLS: TaskStatus[] = ['todo', 'in_progress', 'in_review', 'done'];
type Rect = { x: number; y: number; w: number; h: number };
type Drag = { task: Task; x: number; y: number; offX: number; offY: number; w: number; over: TaskStatus | null };

function DraggableCard({ task, enabled, onStart, onMove, onEnd, children }: {
  task: Task; enabled: boolean; children: React.ReactNode;
  onStart: (t: Task, x: number, y: number, ref: any) => void; onMove: (x: number, y: number) => void; onEnd: (x: number | null, y: number | null) => void;
}) {
  const ref = useRef<any>(null);
  const responder = useMemo(() => PanResponder.create({
    // capture: take the gesture from the card's own button once the pointer really moves (a plain click still opens it)
    onMoveShouldSetPanResponderCapture: (_, g) => enabled && (Math.abs(g.dx) > 6 || Math.abs(g.dy) > 6),
    onPanResponderGrant: (_, g) => onStart(task, g.x0, g.y0, ref.current),
    onPanResponderMove: (_, g) => onMove(g.moveX, g.moveY),
    onPanResponderRelease: (_, g) => onEnd(g.moveX, g.moveY),
    onPanResponderTerminate: () => onEnd(null, null),
    onPanResponderTerminationRequest: () => false,
  }), [task, enabled, onStart, onMove, onEnd]);
  return <View ref={ref} {...(enabled ? responder.panHandlers : {})} style={enabled && Platform.OS === 'web' ? ({ cursor: 'grab', userSelect: 'none' } as any) : undefined}>{children}</View>;
}

/** Wide: the four columns side by side in a plain row. Phone: a sideways-scrolling row (one column at a time). */
function Row({ wide, dragging, children }: { wide: boolean; dragging: boolean; children: React.ReactNode }) {
  if (wide) return <View style={[s.cols, { flex: 1 }]}>{children}</View>;
  return <ScrollView horizontal scrollEnabled={!dragging} contentContainerStyle={s.cols} showsHorizontalScrollIndicator>{children}</ScrollView>;
}

export function KanbanBoard({ params, nameOf, onOpen, reloadKey, onChanged }: {
  params: Record<string, string | undefined>; nameOf: (id: string) => string; onOpen: (id: string) => void; reloadKey: number; onChanged: () => void;
}) {
  const { width, height } = useWindowDimensions();
  const wide = width >= 900;
  const [board, setBoard] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  const [toast, setToast] = useState('');
  const [menu, setMenu] = useState<Task | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const dragRef = useRef<Drag | null>(null);
  const colRefs = useRef<Record<string, any>>({});
  const rects = useRef<Record<string, Rect>>({});
  const box = useRef<any>(null);
  const boxAt = useRef({ x: 0, y: 0 });

  const load = useCallback(async () => {
    try { setBoard(await tasksApi.board(params)); setErr(''); }
    catch (e) { setErr(errText(e, 'The board could not be loaded.')); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(params)]);
  useEffect(() => { load(); }, [load, reloadKey]);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(''), 3500); return () => clearTimeout(t); }, [toast]);

  const move = useCallback(async (t: Task, to: TaskStatus) => {
    if (t.status === to) return;
    if (!(t.allowed_moves || []).includes(to)) {
      setToast((t.open_children || 0) > 0 && to === 'done'
        ? `Finish its ${t.open_children} open subtask${t.open_children === 1 ? '' : 's'} first.`
        : `You cannot move this task to ${STATUS_LABEL[to]}.`);
      return;
    }
    setBoard(b => {   // show the move at once; the reload below brings the server's answer
      if (!b || to === 'cancelled') return b;
      const cols = { ...b.columns } as Board['columns'];
      (Object.keys(cols) as (keyof Board['columns'])[]).forEach(k => { cols[k] = cols[k].filter(x => x.task_id !== t.task_id); });
      if (to in cols) (cols as any)[to] = [{ ...t, status: to, allowed_moves: [] }, ...(cols as any)[to]];
      return { ...b, columns: cols };
    });
    try { await tasksApi.move(t.task_id, to); setToast(`Moved to ${STATUS_LABEL[to]}.`); onChanged(); }
    catch (e) { setToast(errText(e, 'The task could not be moved.')); }
    load();
  }, [load, onChanged]);

  // ----- dragging (wide screens) -----
  const measure = (v: any): Promise<Rect | null> => new Promise(res => {
    if (!v || !(v as any).measureInWindow) return res(null);
    (v as any).measureInWindow((x: number, y: number, w: number, h: number) => res({ x, y, w, h }));
  });
  const colAt = (x: number, y: number): TaskStatus | null => {
    for (const c of COLS) { const r = rects.current[c]; if (r && x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h) return c; }
    return null;
  };
  const onStart = useCallback(async (t: Task, x: number, y: number, ref: any) => {
    const [card, bx] = await Promise.all([measure(ref), measure(box.current)]);
    for (const c of COLS) { const r = await measure(colRefs.current[c]); if (r) rects.current[c] = r; }
    if (bx) boxAt.current = { x: bx.x, y: bx.y };
    const d = { task: t, x, y, offX: card ? x - card.x : 20, offY: card ? y - card.y : 20, w: card?.w || 260, over: t.status };
    dragRef.current = d; setDrag(d);
  }, []);
  const onMove = useCallback((x: number, y: number) => {
    if (!dragRef.current) return;
    const d = { ...dragRef.current, x, y, over: colAt(x, y) };
    dragRef.current = d; setDrag(d);
  }, []);
  const onEnd = useCallback((x: number | null, y: number | null) => {
    const d = dragRef.current;
    dragRef.current = null; setDrag(null);
    if (!d || x == null || y == null) return;
    const to = colAt(x, y);
    if (to && to !== d.task.status) move(d.task, to);
  }, [move]);

  if (!board && !err) return <View style={s.center}><ActivityIndicator color={Colors.primary} /></View>;
  const colH = Math.max(320, height - (wide ? 250 : 300));
  return (
    <View style={{ flex: 1 }} ref={box} testID="tasks-board">
      {err ? <TouchableOpacity onPress={load} style={s.err}><Text style={s.errTxt}>{err} Tap to try again.</Text></TouchableOpacity> : null}
      {toast ? <View style={s.toast} testID="board-toast"><Text style={s.toastTxt}>{toast}</Text></View> : null}
      {!wide && <Text style={s.hint}>Swipe sideways for more columns. Tap “Move” on a card to change its step.</Text>}
      {board && (
        <Row wide={wide} dragging={!!drag}>
          {COLS.map(c => {
            const list = board.columns[c as keyof Board['columns']] || [];
            const over = drag && drag.over === c && c !== drag.task.status;
            const ok = over && (drag!.task.allowed_moves || []).includes(c);
            return (
              <View key={c} ref={r => { colRefs.current[c] = r; }} testID={`board-col-${c}`}
                style={[s.col, wide ? { flex: 1 } : { width: Math.min(300, width - 60) }, over && (ok ? s.colOk : s.colNo)]}>
                <View style={[s.colHead, { borderTopColor: STATUS_COLOR[c] }]}>
                  <Text style={[s.colTitle, { color: STATUS_COLOR[c] }]}>{STATUS_LABEL[c]}</Text>
                  <Text style={s.colCount} testID={`board-count-${c}`}>{list.length}</Text>
                </View>
                {c === 'done' && <Text style={s.colNote}>Finished in the last {board.done_days} days</Text>}
                <ScrollView style={{ maxHeight: colH, flexGrow: 0 }} contentContainerStyle={{ paddingBottom: 8 }} scrollEnabled={!drag} nestedScrollEnabled>
                  {list.length === 0 ? <Text style={s.empty}>{drag && ok ? 'Drop here' : 'Nothing here'}</Text> : list.map(t => (
                    <DraggableCard key={t.task_id} task={t} enabled={wide && (t.allowed_moves || []).length > 0} onStart={onStart} onMove={onMove} onEnd={onEnd}>
                      <View style={drag?.task.task_id === t.task_id ? { opacity: 0.35 } : undefined} testID={`board-card-${t.task_id}`}>
                        <TaskCard task={t} today={board.today} nameOf={nameOf} onPress={() => onOpen(t.task_id)} compact />
                        {(t.allowed_moves || []).length > 0 && (
                          <TouchableOpacity style={s.moveBtn} onPress={() => setMenu(t)} testID={`board-move-${t.task_id}`} accessibilityLabel={`Move ${t.title}`}>
                            <Text style={s.moveTxt}>Move ▾</Text>
                          </TouchableOpacity>
                        )}
                      </View>
                    </DraggableCard>
                  ))}
                </ScrollView>
              </View>
            );
          })}
        </Row>
      )}

      {drag && (   // the card that follows the pointer while dragging
        <View pointerEvents="none" testID="board-ghost" style={[s.ghost, { left: drag.x - drag.offX - boxAt.current.x, top: drag.y - drag.offY - boxAt.current.y, width: drag.w }]}>
          <TaskCard task={drag.task} today={board?.today} nameOf={nameOf} onPress={() => {}} compact />
        </View>
      )}

      <Modal visible={!!menu} transparent animationType="fade" onRequestClose={() => setMenu(null)}>
        <TouchableOpacity style={s.sheetBg} activeOpacity={1} onPress={() => setMenu(null)}>
          <View style={[s.sheet, wide && s.sheetWide]} testID="board-move-menu">
            <Text style={s.sheetH} numberOfLines={2}>Move “{menu?.title}”</Text>
            {(menu?.allowed_moves || []).map(to => (
              <TouchableOpacity key={to} style={s.sheetRow} onPress={() => { const t = menu!; setMenu(null); move(t, to); }} testID={`board-move-to-${to}`}>
                <View style={[s.dot, { backgroundColor: STATUS_COLOR[to] }]} />
                <Text style={[s.sheetTxt, to === 'cancelled' && { color: '#C62828' }]}>{to === 'cancelled' ? 'Cancel task' : `To ${STATUS_LABEL[to]}`}</Text>
              </TouchableOpacity>
            ))}
            {(menu?.open_children || 0) > 0 && <Text style={s.hint}>It has {menu?.open_children} open subtask(s), so it cannot be marked done yet.</Text>}
          </View>
        </TouchableOpacity>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  center: { padding: 40, alignItems: 'center' },
  cols: { flexDirection: 'row', gap: 10, paddingHorizontal: 16, paddingVertical: 6, alignItems: 'flex-start' },
  col: { backgroundColor: '#F6EEF0', borderRadius: 12, padding: 8, borderWidth: 2, borderColor: 'transparent' },
  colOk: { borderColor: '#2E7D32', backgroundColor: '#EEF7EE' },
  colNo: { borderColor: '#E7B4B4', backgroundColor: '#FCEFEF' },
  colHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderTopWidth: 3, paddingTop: 6, paddingHorizontal: 4, marginBottom: 6 },
  colTitle: { fontSize: 14, fontWeight: '800' },
  colCount: { fontSize: 12, fontWeight: '800', color: '#7A6A70', backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2 },
  colNote: { fontSize: 11.5, color: '#9A8A90', marginBottom: 6, paddingHorizontal: 4 },
  empty: { color: '#9A8A90', fontSize: 13, textAlign: 'center', paddingVertical: 24 },
  moveBtn: { alignSelf: 'flex-end', marginTop: -6, marginBottom: 10, paddingHorizontal: 12, minHeight: 32, justifyContent: 'center', borderRadius: 16, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  moveTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  ghost: { position: 'absolute', zIndex: 50, opacity: 0.95, transform: [{ rotate: '2deg' }], shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 12, elevation: 8 },
  hint: { fontSize: 12, color: '#7A6A70', paddingHorizontal: 16, marginBottom: 4 },
  toast: { marginHorizontal: 16, marginBottom: 6, backgroundColor: Colors.deepPlum, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9 },
  toastTxt: { color: '#fff', fontSize: 13, fontWeight: '600' },
  err: { marginHorizontal: 16, backgroundColor: '#FDECEC', borderRadius: 10, padding: 10, marginBottom: 6 },
  errTxt: { color: '#B71C1C', fontSize: 13 },
  sheetBg: { flex: 1, backgroundColor: 'rgba(43,15,24,0.4)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 30 },
  sheetWide: { alignSelf: 'center', width: 420, borderRadius: 16, marginBottom: '20%' as any },
  sheetH: { fontSize: 16, fontWeight: '800', color: Colors.deepPlum, marginBottom: 8 },
  sheetRow: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 48, borderBottomWidth: 1, borderBottomColor: '#F8EEF1' },
  sheetTxt: { fontSize: 15, color: Colors.deepPlum, fontWeight: '600' },
  dot: { width: 10, height: 10, borderRadius: 5 },
});
