// Sales dashboard modals extracted from app/(tabs)/sales.tsx (P2 refactor —
// pure structural move, identical behaviour). Each component destructures the
// SalesTab state/handlers it needs as props (same identifier names as the
// original inline JSX) so the markup below is verbatim. Shared presentational
// helpers are imported directly.
import React from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, Modal, TextInput, Platform, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { formatNum, DhValue, SummaryCard, MiniSparkline } from './salesShared';
import { isoToDisplayDate } from '../../utils/dateFormat';
import { RadarExportBar, TrendPill, DrillLevelPath } from './RadarExport';

// ───────────────────────── Stock Velocity Radar ─────────────────────────
export function VelocityRadarModal({
  showVelocityRadar, setShowVelocityRadar, radarData, selectedArticles,
  setShowSaveDialog, savedViews, applySavedView, shareSavedView, deleteSavedView,
  radarTab, setRadarTab, radarLoading, setRadarDrill, radarSort, setRadarSort, onRadarDownload,
}: any) {
  return (
      <Modal visible={showVelocityRadar} animationType="slide" onRequestClose={() => setShowVelocityRadar(false)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} testID="velocity-radar-modal">
          <View style={{paddingTop:Platform.OS==='ios'?50:24,paddingHorizontal:16,paddingBottom:10,borderBottomWidth:1,borderBottomColor:'#F1F5F9'}}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <View style={{flex:1}}>
                <Text style={{color:'#F4E5A1',fontSize:11,fontWeight:'700',letterSpacing:0.8,color:'#7E1B27'}}>STOCK VELOCITY RADAR</Text>
                <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700',marginTop:2}}>
                  {isoToDisplayDate(radarData?.window?.from)} → {isoToDisplayDate(radarData?.window?.to)}
                </Text>
                {(
                  (Array.isArray(radarData?.branches) && radarData.branches.length > 0) ||
                  (Array.isArray(radarData?.purities) && radarData.purities.length > 0) ||
                  (Array.isArray(radarData?.article_types) && radarData.article_types.length > 0 &&
                   selectedArticles.length > 0)
                ) && (
                  <Text
                    style={{color:'#7E1B27',fontSize:11,fontWeight:'600',marginTop:2}}
                    data-testid="velocity-radar-branch-scope"
                  >
                    {Array.isArray(radarData?.branches) && radarData.branches.length > 0 ? `📍 ${radarData.branches.join(' · ')}` : ''}
                    {selectedArticles.length > 0 ? `${(radarData?.branches?.length || 0) ? ' · ' : ''}🏷 ${selectedArticles.join(' · ')}` : ''}
                    {Array.isArray(radarData?.purities) && radarData.purities.length > 0 ? ` · 💎 ${radarData.purities.join(' · ')}` : ''}
                  </Text>
                )}
              </View>
              <View style={{flexDirection:'row',alignItems:'center',gap:8}}>
                <TouchableOpacity
                  onPress={() => setShowSaveDialog(true)}
                  style={{paddingHorizontal:10,paddingVertical:6,borderRadius:14,backgroundColor:'#F4E5A1',borderWidth:1,borderColor:'#C9A227'}}
                  data-testid="velocity-radar-save-view"
                >
                  <Text style={{color:'#7E1B27',fontSize:12,fontWeight:'700'}}>💾 Save</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => setShowVelocityRadar(false)} data-testid="velocity-radar-close">
                  <Text style={{color:'#7E1B27',fontSize:14,fontWeight:'700'}}>Close</Text>
                </TouchableOpacity>
              </View>
            </View>
            {savedViews.length > 0 && (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                style={{marginTop:10}}
                contentContainerStyle={{gap:6,paddingRight:10}}
                data-testid="velocity-radar-saved-views"
              >
                {savedViews.map((v: any) => (
                  <View
                    key={v.id}
                    style={{flexDirection:'row',alignItems:'center',paddingHorizontal:10,paddingVertical:5,borderRadius:14,backgroundColor:'#FFF',borderWidth:1,borderColor:'#E5E7EB'}}
                  >
                    <TouchableOpacity
                      onPress={() => applySavedView(v)}
                      data-testid={`velocity-radar-saved-view-${v.id}`}
                    >
                      <Text style={{color:'#1F2937',fontSize:12,fontWeight:'600'}}>📌 {v.name}</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      onPress={() => shareSavedView(v)}
                      style={{marginLeft:6}}
                      data-testid={`velocity-radar-share-view-${v.id}`}
                    >
                      <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>📤</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      onPress={() => Alert.alert('Delete view?', `Remove "${v.name}"?`, [
                        {text:'Cancel', style:'cancel'},
                        {text:'Delete', style:'destructive', onPress: () => deleteSavedView(v.id)},
                      ])}
                      style={{marginLeft:6}}
                    >
                      <Text style={{color:'#9CA3AF',fontSize:11,fontWeight:'700'}}>✕</Text>
                    </TouchableOpacity>
                  </View>
                ))}
              </ScrollView>
            )}
            <View style={{flexDirection:'row',marginTop:12,gap:8}}>
              {(['fading','slow','gem'] as const).map(t => {
                const active = radarTab === t;
                const count = radarData?.[t]?.length || 0;
                const colors = {fading:'#B91C1C',slow:'#B45309',gem:'#15803D'};
                const labels = {fading:'🔴 Fading',slow:'🟡 Slow',gem:'🟢 Gems'};
                return (
                  <TouchableOpacity
                    key={t}
                    onPress={() => setRadarTab(t)}
                    style={{
                      flex:1, paddingVertical:10, alignItems:'center',
                      borderRadius:8,
                      backgroundColor: active ? colors[t] : '#F1F5F9',
                    }}
                    data-testid={`velocity-tab-${t}`}
                  >
                    <Text style={{fontSize:12,fontWeight:'700',color: active ? '#FFFFFF' : '#475569'}}>{labels[t]} ({count})</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={{fontSize:11,color:'#6B7280',marginTop:8,lineHeight:14}}>
              {radarTab === 'fading'  && '🔴 Was selling well (≥20 pcs/mo) but recent 3-mo dropped to <50% of prior avg — possible re-order pause candidate.'}
              {radarTab === 'slow'    && '🟡 Never broke through (max single-month pcs <10) — return / exchange negotiation candidates.'}
              {radarTab === 'gem'     && '🟢 Rising star — recent 3-mo avg ≥1.5× prior avg — worth re-ordering more aggressively.'}
            </Text>
            {onRadarDownload && (
              <RadarExportBar sort={radarSort} setSort={setRadarSort} onDownload={(f: string) => onRadarDownload(f)} testPrefix="velocity-radar"
                note="Download = every supplier › product › category › sub-category › collection › make in one file, sorted as chosen." />
            )}
          </View>
          {radarLoading ? (
            <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
              <ActivityIndicator size="large" color="#7E1B27" />
              <Text style={{marginTop:10,color:'#64748B'}}>Computing velocity…</Text>
            </View>
          ) : radarData?.error ? (
            <Text style={{textAlign:'center',color:'#B91C1C',marginTop:20}}>{radarData.error}</Text>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:10}}>
              {(radarData?.[radarTab] || []).map((r: any, i: number) => {
                const tierColor = radarTab === 'fading' ? '#B91C1C' : radarTab === 'slow' ? '#B45309' : '#15803D';
                const arrow = radarTab === 'fading' ? '▼' : radarTab === 'gem' ? '▲' : '·';
                return (
                  <TouchableOpacity
                    key={i}
                    onPress={() => setRadarDrill(r)}
                    activeOpacity={0.7}
                    style={{backgroundColor:'#FFFFFF',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6',borderLeftWidth:4,borderLeftColor:tierColor}}
                    testID={`velocity-row-${radarTab}-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <View style={{flex:1}}>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}} numberOfLines={2}>{r.supplier}</Text>
                        <Text style={{fontSize:11,color:'#64748B',marginTop:2}}>
                          {r.sub_brand} · {r.collection}
                        </Text>
                      </View>
                      <View style={{alignItems:'flex-end',marginLeft:10}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:tierColor}}>
                          {arrow} {r.trend_pct >= 0 ? '+' : ''}{r.trend_pct.toFixed(0)}%
                        </Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:2}}>Tap for products ›</Text>
                      </View>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8,paddingTop:8,borderTopWidth:1,borderTopColor:'#F1F5F9'}}>
                      <View>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>Prior 3-mo avg</Text>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',marginTop:1}}>{r.prior_avg_pcs.toFixed(1)} pcs/mo</Text>
                      </View>
                      <View style={{alignItems:'center'}}>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>Recent 3-mo avg</Text>
                        <Text style={{fontSize:12,fontWeight:'700',color:tierColor,marginTop:1}}>{r.recent_avg_pcs.toFixed(1)} pcs/mo</Text>
                      </View>
                      <View style={{alignItems:'flex-end'}}>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>6-mo total</Text>
                        <DhValue value={`${r.total_pcs} pcs · AED ${formatNum(r.total_amount)}`} style={{fontSize:11,fontWeight:'700',color:'#1565C0',marginTop:1}} />
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {(radarData?.[radarTab] || []).length === 0 && (
                <View style={{padding:30,alignItems:'center'}}>
                  <Text style={{fontSize:36,marginBottom:10}}>🔍</Text>
                  <Text style={{fontSize:13,fontWeight:'700',color:'#475569',textAlign:'center'}}>
                    No {radarTab === 'fading' ? 'fading combos' : radarTab === 'gem' ? 'rising stars' : 'slow movers'} found.
                  </Text>
                  <Text style={{fontSize:11,color:'#94A3B8',marginTop:6,textAlign:'center',lineHeight:16}}>
                    {radarTab !== 'slow'
                      ? "Needs ≥3 months of supplier-tagged sales history.\nRun the backfill script for older months to populate trend data."
                      : "No combinations matched the slow-mover criteria for this period."}
                  </Text>
                </View>
              )}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
  );
}

// ───────────────────────── Save-view dialog ─────────────────────────
export function SaveViewDialog({
  showSaveDialog, setShowSaveDialog, selectedBranches, selectedArticles, selectedPurities,
  period, fromDate, toDate, saveViewName, setSaveViewName, saveCurrentView,
}: any) {
  return (
      <Modal visible={showSaveDialog} animationType="fade" transparent onRequestClose={() => setShowSaveDialog(false)}>
        <TouchableOpacity
          activeOpacity={1}
          onPress={() => setShowSaveDialog(false)}
          style={{flex:1,backgroundColor:'rgba(0,0,0,0.45)',justifyContent:'center',alignItems:'center',padding:20}}
        >
          <TouchableOpacity
            activeOpacity={1}
            style={{backgroundColor:'#FFF',borderRadius:14,padding:18,width:'100%',maxWidth:380,gap:12}}
            data-testid="velocity-radar-save-dialog"
          >
            <Text style={{color:'#1A1A2E',fontSize:16,fontWeight:'700'}}>💾 Save this view</Text>
            <Text style={{color:'#6B7280',fontSize:12}}>
              Give this filter combo a name so you can one-tap restore it later.
            </Text>
            <View style={{padding:10,borderRadius:8,backgroundColor:'#F9FAFB',borderWidth:1,borderColor:'#E5E7EB',gap:4}}>
              {selectedBranches.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>📍 {selectedBranches.join(', ')}</Text>}
              {selectedArticles.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>🏷 {selectedArticles.join(', ')}</Text>}
              {selectedPurities.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>💎 {selectedPurities.join(', ')}</Text>}
              {period === 'custom' && fromDate && toDate && (
                <Text style={{fontSize:11,color:'#374151'}}>🗓 {isoToDisplayDate(fromDate)} → {isoToDisplayDate(toDate)}</Text>
              )}
              {(selectedBranches.length+selectedArticles.length+selectedPurities.length===0 && period !== 'custom') && (
                <Text style={{fontSize:11,color:'#9CA3AF',fontStyle:'italic'}}>No filters active — will save the default view.</Text>
              )}
            </View>
            <TextInput
              value={saveViewName}
              onChangeText={setSaveViewName}
              placeholder='e.g. "Karama 22K Gold Jewellery"'
              placeholderTextColor="#9CA3AF"
              style={{borderWidth:1,borderColor:'#D1D5DB',borderRadius:8,padding:10,fontSize:14,color:'#1F2937'}}
              maxLength={80}
              data-testid="velocity-radar-save-name-input"
              autoFocus
            />
            <View style={{flexDirection:'row',justifyContent:'flex-end',gap:8}}>
              <TouchableOpacity
                onPress={() => { setShowSaveDialog(false); setSaveViewName(''); }}
                style={{paddingHorizontal:14,paddingVertical:8,borderRadius:8}}
                data-testid="velocity-radar-save-cancel"
              >
                <Text style={{color:'#6B7280',fontSize:14,fontWeight:'600'}}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={saveCurrentView}
                style={{paddingHorizontal:14,paddingVertical:8,borderRadius:8,backgroundColor:'#7E1B27'}}
                data-testid="velocity-radar-save-confirm"
              >
                <Text style={{color:'#FFF',fontSize:14,fontWeight:'700'}}>Save</Text>
              </TouchableOpacity>
            </View>
          </TouchableOpacity>
        </TouchableOpacity>
      </Modal>
  );
}

// ───────────────────────── Velocity Radar drill (hierarchical) ─────────────────────────
export function RadarDrillModal({
  radarDrill, setRadarDrill, radarDrillData, radarDrillStack, setRadarDrillStack, radarDrillLoading,
  radarSort, setRadarSort, onRadarDownload,
}: any) {
  return (
      <Modal visible={!!radarDrill} animationType="slide" onRequestClose={() => setRadarDrill(null)} transparent={false}>
        {(() => {
          const r = radarDrill || {};
          const tierColor = r.tier === 'fading' ? '#B91C1C' : r.tier === 'slow' ? '#B45309' : '#15803D';
          const arrow = r.tier === 'fading' ? '▼' : r.tier === 'gem' ? '▲' : '·';
          const d = radarDrillData;
          // pt.515 — fixed order: Supplier › Product › Category › Sub-category › Collection › Make
          const LEVEL_LABELS: Record<string, string> = {
            product: 'Products sold',
            category: 'Categories',
            sub_category: 'Sub-categories',
            collection_drill: 'Collections',
            make: 'Make collections',
          };
          const sectionLabel = LEVEL_LABELS[d?.breakdown_by || 'product'] || 'Products sold';
          const isLeaf = (d?.breakdown_by === 'make');
          const byTrend = (g: any) => (g.movement === 'New' ? 1e9 : g.trend_pct == null ? -1e9 : g.trend_pct);
          const groups = [...(d?.groups || [])].sort((a: any, b: any) => radarSort === 'trend'
            ? (byTrend(b) - byTrend(a)) || (b.pcs - a.pcs) : (b.pcs - a.pcs) || (b.amount - a.amount));
          const goBack = () => {
            if (radarDrillStack.length > 0) {
              setRadarDrillStack(prev => prev.slice(0, -1));
            } else {
              setRadarDrill(null);
            }
          };
          const closeAll = () => setRadarDrill(null);
          const drillInto = (g: any) => {
            if (isLeaf) return;
            setRadarDrillStack(prev => [
              ...prev,
              {breakdown_by: d.breakdown_by, label: g.label},
            ]);
          };
          const breadcrumbs = [r.supplier, ...radarDrillStack.map(s => s.label)];
          return (
            <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="velocity-drill-modal">
              <View style={{paddingTop:Platform.OS==='ios'?50:24,paddingHorizontal:16,paddingBottom:12,backgroundColor:'#FAF7F2',borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
                <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
                  <TouchableOpacity onPress={goBack} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid="velocity-drill-back">
                    <Text style={{color:'#1565C0',fontSize:24,marginRight:6}}>‹</Text>
                    <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700',flex:1}} numberOfLines={1}>
                      {radarDrillStack.length === 0
                        ? r.supplier
                        : (radarDrillStack[radarDrillStack.length - 1]?.label || r.supplier)}
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity onPress={closeAll} data-testid="velocity-drill-close">
                    <Text style={{color:'#7E1B27',fontSize:13,fontWeight:'700'}}>Close</Text>
                  </TouchableOpacity>
                </View>
                <Text style={{fontSize:11,color:'#64748B',marginTop:4,marginLeft:30}} numberOfLines={2} testID="velocity-drill-breadcrumbs">
                  {breadcrumbs.join(' › ')}
                </Text>
                <DrillLevelPath depth={radarDrillStack.length + 1} />
                <RadarExportBar sort={radarSort} setSort={setRadarSort} testPrefix="velocity-drill"
                  onDownload={onRadarDownload ? (f: string) => onRadarDownload(f, r.supplier) : null}
                  note={onRadarDownload ? `Download = ${r.supplier} with every level in one file.` : ''} />
                {radarDrillStack.length === 0 && (
                  <Text style={{fontSize:10,color:'#94A3B8',marginTop:8}} testID="velocity-drill-flag">
                    Radar flagged: collection {r.collection || '—'} · make {r.sub_brand || '—'}
                  </Text>
                )}
                {radarDrillStack.length === 0 && (
                  <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginTop:6,paddingTop:8,borderTopWidth:1,borderTopColor:'#E5E7EB'}}>
                    <View>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Prior 3-mo</Text>
                      <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E'}}>{(r.prior_avg_pcs||0).toFixed(1)} pcs/mo</Text>
                    </View>
                    <View style={{alignItems:'center'}}>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Trend</Text>
                      <Text style={{fontSize:14,fontWeight:'800',color:tierColor}}>{arrow} {(r.trend_pct||0) >= 0 ? '+' : ''}{(r.trend_pct||0).toFixed(0)}%</Text>
                    </View>
                    <View style={{alignItems:'flex-end'}}>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Recent 3-mo</Text>
                      <Text style={{fontSize:13,fontWeight:'700',color:tierColor}}>{(r.recent_avg_pcs||0).toFixed(1)} pcs/mo</Text>
                    </View>
                  </View>
                )}
              </View>

              {radarDrillLoading ? (
                <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
                  <ActivityIndicator size="large" color="#7E1B27" />
                  <Text style={{marginTop:10,color:'#64748B',fontSize:12}}>Loading {sectionLabel.toLowerCase()}…</Text>
                </View>
              ) : d?.error ? (
                <View style={{padding:30,alignItems:'center'}}>
                  <Text style={{fontSize:13,color:'#B91C1C',textAlign:'center'}}>{d.error}</Text>
                </View>
              ) : !d ? null : (
                <ScrollView style={{flex:1}} contentContainerStyle={{padding:12}}>
                  <View style={{flexDirection:'row',gap:8,marginBottom:12}}>
                    <SummaryCard color="#2E7D32" label="ITEMS" value={(d.totals?.items||0).toLocaleString()} />
                    <SummaryCard color="#1A1A2E" label="PIECES" value={(d.totals?.pcs||0).toLocaleString()} />
                    <SummaryCard color="#1565C0" label="AMOUNT (AED)" value={formatNum(d.totals?.amount||0)} />
                    <SummaryCard color="#7E1B27" label={sectionLabel.split(' ')[0].toUpperCase()} value={String(d.totals?.group_count||0)} />
                  </View>

                  <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:8,marginLeft:2}}>
                    <Text style={{fontSize:11,color:'#64748B'}}>
                      Window: {isoToDisplayDate(d.window?.from)} → {isoToDisplayDate(d.window?.to)}
                    </Text>
                    <TrendPill g={d.totals} testID="velocity-drill-total-trend" />
                  </View>

                  <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'baseline',marginBottom:8,marginLeft:2}}>
                    <Text style={{fontSize:13,fontWeight:'800',color:'#1A1A2E'}}>{sectionLabel}</Text>
                    {!isLeaf && (
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Tap a row to drill deeper ›</Text>
                    )}
                  </View>

                  {groups.length === 0 ? (
                    <View style={{padding:20,alignItems:'center'}}>
                      <Text style={{fontSize:12,color:'#94A3B8'}}>No {sectionLabel.toLowerCase()} for this scope.</Text>
                    </View>
                  ) : (
                    groups.map((g: any, i: number) => {
                      const RowComp: any = isLeaf ? View : TouchableOpacity;
                      const rowProps = isLeaf ? {} : {onPress: () => drillInto(g), activeOpacity: 0.7};
                      return (
                        <RowComp
                          key={`${d.breakdown_by}-${g.label}-${i}`}
                          {...rowProps}
                          style={{backgroundColor:'#FFFFFF',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6',borderLeftWidth:3,borderLeftColor:'#1565C0'}}
                          testID={`velocity-drill-row-${i}`}
                        >
                          <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                            <View style={{flex:1,marginRight:8}}>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}} numberOfLines={1}>{g.label}</Text>
                              {g.secondary_label && (
                                <Text style={{fontSize:11,color:'#64748B',marginTop:1}} numberOfLines={1}>{g.secondary_label}</Text>
                              )}
                            </View>
                            <View style={{marginRight:8,justifyContent:'center'}}>
                              <MiniSparkline series={g.monthly} color={tierColor} />
                            </View>
                            <View style={{alignItems:'flex-end'}}>
                              <Text style={{fontSize:13,fontWeight:'800',color:'#1565C0'}}>{g.share_pct.toFixed(1)}%</Text>
                              <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>of total {isLeaf ? 'sales' : 'pieces'}</Text>
                              <TrendPill g={g} testID={`velocity-drill-trend-${i}`} />
                            </View>
                          </View>
                          <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8,paddingTop:8,borderTopWidth:1,borderTopColor:'#F1F5F9'}}>
                            <View>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Items</Text>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}}>{g.items.toLocaleString()}</Text>
                            </View>
                            <View style={{alignItems:'center'}}>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Pieces</Text>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}}>{g.pcs.toLocaleString()}</Text>
                            </View>
                            <View style={{alignItems:'flex-end'}}>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Amount</Text>
                              <DhValue value={formatNum(g.amount)} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                            </View>
                          </View>
                        </RowComp>
                      );
                    })
                  )}
                  <View style={{height:40}}/>
                </ScrollView>
              )}
            </View>
          );
        })()}
      </Modal>
  );
}

// ───────────────────────── Dashboard Pivot view ─────────────────────────
export function PivotModal({
  showPivotModal, setShowPivotModal, pivotDim, setPivotDim, canExport, handlePivotDownload,
  pivotDownloading, pivotElapsed, pivotSearch, setPivotSearch, pivotSort, setPivotSort,
  pivotSortDir, setPivotSortDir, pivotLoading, pivotData,
}: any) {
  return (
      <Modal visible={showPivotModal} animationType="slide" onRequestClose={() => setShowPivotModal(false)} transparent={false}>
        <SafeAreaView style={{flex:1,backgroundColor:'#F5F5F0'}}>
          <View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between',padding:14,backgroundColor:'#7C3AED'}}>
            <Text style={{fontSize:16,fontWeight:'700',color:'#fff'}} data-testid="pivot-modal-title">📊 Pivot View</Text>
            <TouchableOpacity onPress={() => setShowPivotModal(false)} data-testid="pivot-modal-close" hitSlop={{top:8,bottom:8,left:8,right:8}}>
              <Text style={{fontSize:20,color:'#fff',fontWeight:'700'}}>×</Text>
            </TouchableOpacity>
          </View>

          <View style={{padding:12,backgroundColor:'#fff',borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
            <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginBottom:6}}>GROUP BY</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{gap:6}}>
              {([
                ['supplier_name','Supplier'],
                ['collection','Collection'],
                ['sub_brand','Sub-Brand'],
                ['category','Category'],
                ['sub_category','Sub-Category'],
                ['gender','Gender'],
                ['metal_color','Metal Color'],
                ['purity','Purity'],
                ['branch','Branch'],
                ['article_type','Article Type'],
                ['employee','Employee'],
                ['product','Product'],
              ] as const).map(([key, label]) => {
                const isActive = pivotDim === key;
                return (
                  <TouchableOpacity
                    key={key}
                    onPress={() => setPivotDim(key)}
                    style={{
                      paddingHorizontal:12,paddingVertical:6,borderRadius:14,
                      backgroundColor:isActive?'#7C3AED':'#F1F5F9',
                      borderWidth:1,borderColor:isActive?'#7C3AED':'#E5E7EB',
                    }}
                    data-testid={`pivot-dim-${key}`}
                  >
                    <Text style={{fontSize:11,fontWeight:'700',color:isActive?'#fff':'#475569'}}>{label}</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
          </View>

          <View style={{padding:10,backgroundColor:'#fff',borderBottomWidth:1,borderBottomColor:'#E5E7EB',gap:8}}>
            {canExport && (
            <View style={{flexDirection:'row',gap:6}}>
              <TouchableOpacity
                onPress={() => handlePivotDownload('pdf')}
                disabled={!!pivotDownloading}
                style={{flex:1,backgroundColor:pivotDownloading==='pdf'?'#94A3B8':'#C04365',paddingVertical:9,borderRadius:8,alignItems:'center'}}
                data-testid="pivot-export-pdf-btn"
              >
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {pivotDownloading==='pdf' ? `Generating... ${pivotElapsed}s` : '↓ Download PDF'}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => handlePivotDownload('excel')}
                disabled={!!pivotDownloading}
                style={{flex:1,backgroundColor:pivotDownloading==='excel'?'#94A3B8':'#15803D',paddingVertical:9,borderRadius:8,alignItems:'center'}}
                data-testid="pivot-export-excel-btn"
              >
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {pivotDownloading==='excel' ? `Generating... ${pivotElapsed}s` : '↓ Download Excel'}
                </Text>
              </TouchableOpacity>
            </View>
            )}
            <TextInput
              value={pivotSearch}
              onChangeText={setPivotSearch}
              placeholder="🔍 Filter rows by name…"
              placeholderTextColor="#94A3B8"
              style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
              data-testid="pivot-search-input"
              autoCorrect={false}
              autoCapitalize="characters"
            />
            <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
              <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
              {([
                ['amount', 'Amount'],
                ['weight', 'Weight'],
                ['items', 'Items'],
                ['name', 'Name'],
              ] as const).map(([key, label]) => {
                const isActive = pivotSort === key;
                return (
                  <TouchableOpacity
                    key={key}
                    onPress={() => {
                      if (isActive) {
                        setPivotSortDir(d => d === 'desc' ? 'asc' : 'desc');
                      } else {
                        setPivotSort(key);
                        setPivotSortDir(key === 'name' ? 'asc' : 'desc');
                      }
                    }}
                    style={{
                      paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                      backgroundColor:isActive?'#1A1A2E':'#fff',
                      borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                    }}
                    data-testid={`pivot-sort-${key}`}
                  >
                    <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                      {label}{isActive ? (pivotSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          </View>

          {pivotLoading ? (
            <ActivityIndicator size="large" color="#7C3AED" style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1}} contentContainerStyle={{padding:12}}>
              {(() => {
                const rows = (pivotData?.rows || []).slice();
                const q = pivotSearch.trim().toUpperCase();
                let list = q ? rows.filter((r:any) => String(r.key||'').toUpperCase().includes(q)) : rows;
                const sortKey = {amount:'net_amount', weight:'gross_wt', items:'items', name:'key'}[pivotSort] || 'net_amount';
                list = list.sort((a:any, b:any) => {
                  const va = a[sortKey], vb = b[sortKey];
                  if (typeof va === 'string' || typeof vb === 'string') return (pivotSortDir==='asc'?1:-1) * String(va||'').localeCompare(String(vb||''));
                  return (pivotSortDir==='asc'?1:-1) * (((vb||0) - (va||0)));
                });
                if (!list.length) return <Text style={{textAlign:'center',color:'#94A3B8',marginTop:30,fontSize:12}}>{q ? `No rows match "${pivotSearch}"` : 'No data for this pivot.'}</Text>;
                const totals = pivotData?.totals || {};
                return (
                  <>
                    <View style={{flexDirection:'row',justifyContent:'space-around',backgroundColor:'#fff',padding:12,borderRadius:10,marginBottom:10,borderWidth:1,borderColor:'#E5E7EB'}}>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Rows</Text><Text style={{fontSize:14,fontWeight:'700',color:'#7C3AED'}}>{list.length}</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Items</Text><Text style={{fontSize:14,fontWeight:'700',color:'#2E7D32'}}>{(totals.items||0).toLocaleString()}</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Weight</Text><Text style={{fontSize:14,fontWeight:'700',color:'#D4A017'}}>{(totals.gross_wt||0).toLocaleString(undefined,{maximumFractionDigits:3})} g</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Amount</Text><Text style={{fontSize:14,fontWeight:'700',color:'#1565C0'}}>AED {(totals.net_amount||0).toLocaleString(undefined,{maximumFractionDigits:0})}</Text></View>
                    </View>
                    {list.map((r:any, i:number) => (
                      <View key={i} style={{backgroundColor:'#fff',borderRadius:8,padding:12,marginBottom:6,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`pivot-row-${i}`}>
                        <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={1}>{i+1}. {r.key}</Text>
                          <Text style={{fontSize:10,color:'#64748B',marginLeft:6}}>{r.items} items</Text>
                        </View>
                        <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:6}}>
                          <Text style={{fontSize:11,color:'#D4A017',fontWeight:'600'}}>{(r.gross_wt||0).toFixed(3)} g</Text>
                          <Text style={{fontSize:11,color:'#1565C0',fontWeight:'700'}}>AED {(r.net_amount||0).toLocaleString(undefined,{maximumFractionDigits:0})}</Text>
                          <Text style={{fontSize:10,color:'#64748B'}}>{(r.share_pct||0).toFixed(1)}%</Text>
                        </View>
                      </View>
                    ))}
                  </>
                );
              })()}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </SafeAreaView>
      </Modal>
  );
}
