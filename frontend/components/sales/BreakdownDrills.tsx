// Per-drill sub-components extracted from BreakdownModal.tsx (P2 refactor —
// pure structural move, byte-identical bodies). Each receives the BreakdownModal
// state/handlers it needs as props (same identifier names as the original blocks).
import React from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, Modal, TextInput, Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { s } from './sales.styles';
import { formatNum, DhValue, SummaryCard, DrillModalHeader } from './salesShared';
import { isoToDisplayDate } from '../../utils/dateFormat';

export function StockDrillModal(props: any) {
  const { stockDrill, setStockDrill, stockSearch, setStockSearch, stockSort, setStockSort, stockSortDir, setStockSortDir, lastGroupByPref, setLastGroupByPref, STOCK_GROUPBY_PREF_KEY, fetchStockDetail, filterParams, canExport, downloading, setDownloading, downloadElapsed, setDownloadToast, pushRecent } = props;
    const groupOptions: {key: string; label: string}[] = [
      {key: '',              label: 'Items'},
      {key: 'supplier_name', label: 'Supplier'},
      {key: 'sub_brand',     label: 'Sub-Brand'},
      {key: 'collection',    label: 'Collection'},
      {key: 'gender',        label: 'Gender'},
      {key: 'category',      label: 'Category'},
      {key: 'sub_category',  label: 'Sub-Category'},
      {key: 'metal_color',   label: 'Metal Color'},
    ];
    const t = stockDrill.data?.totals || {items: 0, pcs: 0, gross_wt: 0, net_amount: 0};
    const isGrouped = stockDrill.data?.mode === 'grouped';
    // v213.11 (19/05/2026): Apply same search/sort to the on-screen list
    // so what the user sees IS what they download. Search hits across the
    // common item attributes. Grouped mode (supplier/sub-brand/etc.) has
    // its own server-side aggregation so we only apply search to the
    // group key + sort by amount/weight/pcs.
    const _q = (stockSearch || '').trim().toUpperCase();
    const _sortKey: Record<string, (x: any) => any> = {
      amount: (x) => x.net_amount || 0,
      weight: (x) => x.gross_wt || 0,
      pcs:    (x) => x.pcs || x.items || 0,
      date:   (x) => x.date || '',
      product:(x) => (x.product || x.key || '').toUpperCase(),
      supplier:(x) => (x.supplier_name || x.key || '').toUpperCase(),
    };
    const _keyFn = _sortKey[stockSort] || _sortKey.amount;
    const _sortMul = stockSortDir === 'asc' ? 1 : -1;
    const _items = (stockDrill.data?.items || []).filter((it: any) => {
      if (!_q) return true;
      const fields = ['product','supplier_name','sub_brand','collection','category','sub_category','branch','barcode','article_code'];
      return fields.some(f => (it[f] && String(it[f]).toUpperCase().includes(_q)));
    }).slice().sort((a: any, b: any) => {
      const va = _keyFn(a), vb = _keyFn(b);
      if (typeof va === 'string' || typeof vb === 'string') return _sortMul * String(va || '').localeCompare(String(vb || ''));
      return _sortMul * (((vb || 0) - (va || 0)));
    });
    const _groups = (stockDrill.data?.groups || []).filter((g: any) => !_q || String(g.key || '').toUpperCase().includes(_q))
      .slice().sort((a: any, b: any) => {
        const va = _keyFn(a), vb = _keyFn(b);
        if (typeof va === 'string' || typeof vb === 'string') return _sortMul * String(va || '').localeCompare(String(vb || ''));
        return _sortMul * (((vb || 0) - (va || 0)));
      });
    const _dimVal = stockDrill.metalColor || stockDrill.catValue || stockDrill.supplierName || stockDrill.subBrand || stockDrill.collection || stockDrill.gender || stockDrill.subCategory;
    const headerTitle = stockDrill.product
      ? `${stockDrill.purity} · ${stockDrill.product}`
      : (_dimVal ? `${stockDrill.purity} · ${_dimVal}` : `${stockDrill.purity} Products`);
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setStockDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="stock-drill-fullscreen">
          <View style={{paddingHorizontal:16,paddingTop:Platform.OS==='ios'?50:24,paddingBottom:12,borderBottomWidth:1,borderBottomColor:'#F1F5F9'}}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <TouchableOpacity onPress={() => setStockDrill(null)} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid="stock-drill-back">
                <Text style={{fontSize:18,color:'#1A1A2E',marginRight:6}}>‹</Text>
                <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700'}} numberOfLines={2}>{headerTitle}</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => setStockDrill(null)} data-testid="stock-drill-close">
                <Text style={{color:'#7E1B27',fontSize:14,fontWeight:'700'}}>Close</Text>
              </TouchableOpacity>
            </View>
            {/* v213.11 (19/05/2026): Stock-Drill Toolkit — Download PDF/Excel,
                Search input, and Sort tabs. Same UX pattern as the Purity
                Products page. All filters apply both client-side (for the
                on-screen list below) AND get passed to the backend so the
                downloaded file matches what the user sees. */}
            <View style={{marginTop:10,gap:8}} data-testid="stock-drill-toolkit">
              {canExport && (
              <View style={{flexDirection:'row',gap:8}}>
                <TouchableOpacity
                  onPress={() => {
                    if (!filterParams) return;
                    setDownloading('pdf');
                    const params = new URLSearchParams({
                      employee_id: filterParams.employee_id,
                      purity: stockDrill.purity,
                      period: filterParams.period,
                      year: String(filterParams.year),
                      format: 'pdf',
                      sort: stockSort,
                      sort_dir: stockSortDir,
                    });
                    if (stockDrill.articleType) params.set('article_type', stockDrill.articleType);
                    if (stockDrill.product)     params.set('product', stockDrill.product);
                    // pt.468 — same row-drill filters the on-screen list uses (collection / sub-brand / …), else the file was ALL items of the purity
                    if (stockDrill.subCategory)  params.set('sub_category', stockDrill.subCategory);
                    if (stockDrill.metalColor)   params.set('metal_color', stockDrill.metalColor);
                    if (stockDrill.catValue)     params.set('category', stockDrill.catValue);
                    if (stockDrill.supplierName) params.set('supplier_name', stockDrill.supplierName);
                    if (stockDrill.subBrand)     params.set('sub_brand', stockDrill.subBrand);
                    if (stockDrill.collection)   params.set('collection', stockDrill.collection);
                    if (stockDrill.gender)       params.set('gender', stockDrill.gender);
                    if (filterParams.month)     params.set('month', String(filterParams.month));
                    if (filterParams.from_date) params.set('from_date', filterParams.from_date);
                    if (filterParams.to_date)   params.set('to_date', filterParams.to_date);
                    if (filterParams.branch)    params.set('branch', filterParams.branch);
                    if (stockSearch.trim())     params.set('search', stockSearch.trim());
                    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
                      ? 'https://nishka-backend.onrender.com/api'
                      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
                    const url = `${baseUrl}/sales-dashboard/v2/stock-detail-export?${params.toString()}`;
                    (async () => {
                      try {
                        if (Platform.OS === 'web' && typeof window !== 'undefined') {
                          const ctrl = new AbortController();
                          const ht = setTimeout(() => ctrl.abort(), 90 * 1000);
                          try {
                            const res = await fetch(url, { signal: ctrl.signal });
                            if (!res.ok) throw new Error(`HTTP ${res.status}`);
                            const blob = await res.blob();
                            const cd = res.headers.get('content-disposition') || '';
                            const fn = cd.match(/filename="([^"]+)"/)?.[1] || `Stock_Detail.pdf`;
                            const bu = URL.createObjectURL(blob);
                            const a = document.createElement('a'); a.href = bu; a.download = fn;
                            document.body.appendChild(a); a.click(); document.body.removeChild(a);
                            setTimeout(() => URL.revokeObjectURL(bu), 5000);
                            const sk = Math.max(1, Math.round(blob.size / 1024));
                            setDownloadToast({filename: fn, sizeKb: sk, fmt: 'pdf'});
                            pushRecent({filename: fn, sizeKb: sk, fmt: 'pdf', url, at: Date.now()});
                          } finally { clearTimeout(ht); }
                        } else {
                          const { Linking } = require('react-native');
                          await Linking.openURL(url);
                        }
                      } catch (e: any) {
                        if (typeof window !== 'undefined') window.alert(`PDF failed: ${e?.message || 'unknown'}`);
                      } finally {
                        setDownloading(null);
                      }
                    })();
                  }}
                  disabled={!!downloading}
                  style={{flex:1,backgroundColor:downloading==='pdf'?'#94A3B8':'#C04365',borderRadius:8,paddingVertical:9,alignItems:'center'}}
                  data-testid="stock-detail-pdf-btn"
                >
                  <Text style={{color:'#FFFFFF',fontSize:12,fontWeight:'700'}}>
                    {downloading==='pdf' ? `Generating... ${downloadElapsed}s` : '⬇ Download Stock Detail (PDF)'}
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity
                  onPress={() => {
                    if (!filterParams) return;
                    setDownloading('excel');
                    const params = new URLSearchParams({
                      employee_id: filterParams.employee_id,
                      purity: stockDrill.purity,
                      period: filterParams.period,
                      year: String(filterParams.year),
                      format: 'xlsx',
                      sort: stockSort,
                      sort_dir: stockSortDir,
                    });
                    if (stockDrill.articleType) params.set('article_type', stockDrill.articleType);
                    if (stockDrill.product)     params.set('product', stockDrill.product);
                    // pt.468 — same row-drill filters the on-screen list uses (collection / sub-brand / …), else the file was ALL items of the purity
                    if (stockDrill.subCategory)  params.set('sub_category', stockDrill.subCategory);
                    if (stockDrill.metalColor)   params.set('metal_color', stockDrill.metalColor);
                    if (stockDrill.catValue)     params.set('category', stockDrill.catValue);
                    if (stockDrill.supplierName) params.set('supplier_name', stockDrill.supplierName);
                    if (stockDrill.subBrand)     params.set('sub_brand', stockDrill.subBrand);
                    if (stockDrill.collection)   params.set('collection', stockDrill.collection);
                    if (stockDrill.gender)       params.set('gender', stockDrill.gender);
                    if (filterParams.month)     params.set('month', String(filterParams.month));
                    if (filterParams.from_date) params.set('from_date', filterParams.from_date);
                    if (filterParams.to_date)   params.set('to_date', filterParams.to_date);
                    if (filterParams.branch)    params.set('branch', filterParams.branch);
                    if (stockSearch.trim())     params.set('search', stockSearch.trim());
                    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
                      ? 'https://nishka-backend.onrender.com/api'
                      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
                    const url = `${baseUrl}/sales-dashboard/v2/stock-detail-export?${params.toString()}`;
                    (async () => {
                      try {
                        if (Platform.OS === 'web' && typeof window !== 'undefined') {
                          const ctrl = new AbortController();
                          const ht = setTimeout(() => ctrl.abort(), 90 * 1000);
                          try {
                            const res = await fetch(url, { signal: ctrl.signal });
                            if (!res.ok) throw new Error(`HTTP ${res.status}`);
                            const blob = await res.blob();
                            const cd = res.headers.get('content-disposition') || '';
                            const fn = cd.match(/filename="([^"]+)"/)?.[1] || `Stock_Detail.xlsx`;
                            const bu = URL.createObjectURL(blob);
                            const a = document.createElement('a'); a.href = bu; a.download = fn;
                            document.body.appendChild(a); a.click(); document.body.removeChild(a);
                            setTimeout(() => URL.revokeObjectURL(bu), 5000);
                            const sk = Math.max(1, Math.round(blob.size / 1024));
                            setDownloadToast({filename: fn, sizeKb: sk, fmt: 'excel'});
                            pushRecent({filename: fn, sizeKb: sk, fmt: 'excel', url, at: Date.now()});
                          } finally { clearTimeout(ht); }
                        } else {
                          const { Linking } = require('react-native');
                          await Linking.openURL(url);
                        }
                      } catch (e: any) {
                        if (typeof window !== 'undefined') window.alert(`Excel failed: ${e?.message || 'unknown'}`);
                      } finally {
                        setDownloading(null);
                      }
                    })();
                  }}
                  disabled={!!downloading}
                  style={{flex:1,backgroundColor:downloading==='excel'?'#94A3B8':'#15803D',borderRadius:8,paddingVertical:9,alignItems:'center'}}
                  data-testid="stock-detail-xlsx-btn"
                >
                  <Text style={{color:'#FFFFFF',fontSize:12,fontWeight:'700'}}>
                    {downloading==='excel' ? `Generating... ${downloadElapsed}s` : '⬇ Download Stock Detail (Excel)'}
                  </Text>
                </TouchableOpacity>
              </View>
              )}
              {/* Search */}
              <TextInput
                value={stockSearch}
                onChangeText={setStockSearch}
                placeholder="🔍 Filter by product, supplier, sub-brand…"
                placeholderTextColor="#94A3B8"
                style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
                data-testid="stock-detail-search-input"
                autoCorrect={false}
                autoCapitalize="characters"
              />
              {/* Sort tabs */}
              <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
                <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
                {([
                  ['amount', 'Amount'],
                  ['weight', 'Weight'],
                  ['pcs', 'Pcs'],
                  ['date', 'Date'],
                  ['product', 'Product'],
                  ['supplier', 'Supplier'],
                ] as const).map(([key, label]) => {
                  const isActive = stockSort === key;
                  return (
                    <TouchableOpacity
                      key={key}
                      onPress={() => {
                        if (isActive) {
                          setStockSortDir(d => d === 'desc' ? 'asc' : 'desc');
                        } else {
                          setStockSort(key);
                          setStockSortDir(['product','supplier','date'].includes(key) ? 'asc' : 'desc');
                        }
                      }}
                      style={{
                        paddingHorizontal:8,paddingVertical:4,borderRadius:6,
                        backgroundColor:isActive?'#1A1A2E':'#fff',
                        borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                      }}
                      data-testid={`stock-detail-sort-${key}`}
                    >
                      <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                        {label}{isActive ? (stockSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          </View>

          {/* Totals strip — v213.30 + v213.32: harmonised + extracted to <SummaryCard/>. */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#2E7D32" label="Items"  value={t.items.toLocaleString()} />
            <SummaryCard color="#1A1A2E" label="Pieces" value={t.pcs.toLocaleString()} />
            <SummaryCard color="#D4A017" label="Weight" value={`${(t.gross_wt||0).toFixed(1)} g`} />
            <SummaryCard color="#1565C0" label="Amount"
              valueElement={<DhValue value={`AED ${formatNum(t.net_amount||0)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
          </View>

          {/* Group-by chips */}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{maxHeight:48,marginTop:10}} contentContainerStyle={{paddingHorizontal:12,gap:6,alignItems:'center'}}>
            {groupOptions.map(({key, label}) => {
              const active = (stockDrill.groupBy || '') === key;
              return (
                <TouchableOpacity
                  key={key || 'flat'}
                  onPress={() => {
                    // v213.27: persist the chip choice per-device so the
                    // next stock drill auto-applies it.
                    const newPref = key || null;
                    setLastGroupByPref(newPref);
                    AsyncStorage.setItem(STOCK_GROUPBY_PREF_KEY, newPref || '').catch(() => {});
                    fetchStockDetail(stockDrill.purity, {
                      product: stockDrill.product, articleType: stockDrill.articleType,
                      category: stockDrill.category, groupBy: newPref,
                    });
                  }}
                  style={{
                    paddingHorizontal:14, paddingVertical:7, borderRadius:18,
                    backgroundColor: active ? '#7E1B27' : '#F1F5F9',
                    borderWidth:1, borderColor: active ? '#7E1B27' : '#E2E8F0',
                  }}
                  data-testid={`stock-group-chip-${key || 'flat'}`}
                >
                  <Text style={{fontSize:12, fontWeight:'700', color: active ? '#FFFFFF' : '#475569'}}>
                    {key ? `By ${label}` : 'Items'}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </ScrollView>

          {stockDrill.loading ? (
            <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
              <ActivityIndicator size="large" color="#7E1B27" />
              <Text style={{marginTop:10,color:'#64748B'}}>Loading stock detail…</Text>
            </View>
          ) : stockDrill.data?.error ? (
            <Text style={{marginTop:20,textAlign:'center',color:'#B91C1C'}}>{stockDrill.data.error}</Text>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}}>
              {isGrouped ? (
                /* Grouped buckets — one card per supplier/sub-brand/etc. */
                _groups.map((g: any, i: number) => {
                  const pctAmt = t.net_amount > 0 ? (g.net_amount / t.net_amount * 100).toFixed(1) : '0';
                  return (
                    <View key={i} style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`stock-group-row-${i}`}>
                      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>{g.key}</Text>
                        <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{g.items} items · {g.pcs} pcs</Text>
                      </View>
                      <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{g.gross_wt.toFixed(3)} gm</Text>
                        <DhValue value={`AED ${formatNum(g.net_amount)} (${pctAmt}%)`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                      </View>
                    </View>
                  );
                })
              ) : (
                /* Flat items — each row shows every stock attribute */
                _items.map((it: any, i: number) => (
                  <View key={i} style={{backgroundColor:'#fff',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`stock-item-row-${i}`}>
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start',marginBottom:6}}>
                      <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>
                        {it.product || '—'} · <Text style={{color:'#64748B',fontWeight:'600'}}>{it.branch || ''}</Text>
                      </Text>
                      <DhValue value={`AED ${formatNum(it.net_amount||0)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0',marginLeft:8}} />
                    </View>
                    {/* Attribute chips — compact, two columns */}
                    <View style={{flexDirection:'row',flexWrap:'wrap',gap:6}}>
                      {it.supplier_name ? <Text style={s.stockChip}>🏭 {it.supplier_name.slice(0,28)}</Text> : null}
                      {it.sub_brand     ? <Text style={s.stockChip}>📛 {it.sub_brand}</Text> : null}
                      {it.collection    ? <Text style={s.stockChip}>📚 {it.collection}</Text> : null}
                      {it.gender        ? <Text style={s.stockChip}>👤 {it.gender}</Text> : null}
                      {it.category      ? <Text style={s.stockChip}>🏷 {it.category}</Text> : null}
                      {it.sub_category  ? <Text style={s.stockChip}>↳ {it.sub_category}</Text> : null}
                      {it.metal_color   ? <Text style={s.stockChip}>🎨 {it.metal_color}</Text> : null}
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:6}}>
                      <Text style={{fontSize:11,color:'#64748B'}}>
                        Pcs <Text style={{color:'#1A1A2E',fontWeight:'700'}}>{it.pcs}</Text> · Wt <Text style={{color:'#D4A017',fontWeight:'700'}}>{(it.gross_wt||0).toFixed(3)}g</Text>
                      </Text>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>{isoToDisplayDate(it.date)} · {it.invoice_no || ''}</Text>
                    </View>
                  </View>
                ))
              )}
              {stockDrill.data?.truncated && (
                <Text style={{fontSize:11,color:'#B91C1C',textAlign:'center',marginVertical:12,fontWeight:'600'}}>
                  Showing first {stockDrill.data.returned} of {t.items} items — use Group by chips to summarise instead.
                </Text>
              )}
              {((isGrouped ? _groups : _items) || []).length === 0 && (
                <Text style={s.tapHint}>{stockSearch ? `No items match "${stockSearch}"` : 'No stock items match this filter.'}</Text>
              )}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
}

export function CategoryDrillModal(props: any) {
  const { categoryDrill, setCategoryDrill, onClose, loadingCategories, fetchStockDetail } = props;
    const totalWt = categoryDrill.categories.reduce((s: number, c: any) => s + c.gross_wt, 0);
    const totalAmt = categoryDrill.categories.reduce((s: number, c: any) => s + c.net_amount, 0);
    const totalItems = categoryDrill.categories.reduce((s: number, c: any) => s + c.count, 0);
    const totalDmCarat = categoryDrill.categories.reduce((s: number, c: any) => s + (c.diamond_carat || 0), 0);
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setCategoryDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="category-drill-fullscreen">
          <DrillModalHeader
            title={categoryDrill.product}
            titleFontSize={14}
            titleNumberOfLines={2}
            onBack={() => setCategoryDrill(null)}
            onClose={onClose}
            backTestId="category-drill-back"
          />
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#D4A017" label="Total Weight" value={`${totalWt.toFixed(3)} gm`} />
            <SummaryCard color="#1565C0" label="Total Amount"
              valueElement={<DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
            <SummaryCard color="#2E7D32" label="Total Items" value={totalItems.toLocaleString()} />
            {totalDmCarat > 0 && (
              <SummaryCard color="#7C3AED" label="Diamond Carat" value={`${totalDmCarat.toFixed(3)} ct`} />
            )}
          </View>
          {loadingCategories ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}}>
              {/* v212.2 (18/05/2026): "Show All Stock Items" entry to Level-4.
                  Lets the user skip the per-category step and jump straight to
                  the itemised stock detail for the whole product.
                  v213.26 (19/05/2026): de-emphasised — was a full-width solid
                  maroon button that dominated the page and competed with the
                  category list (the actual reason to be on this screen).
                  Now a slim right-aligned outline chip so the eye lands on
                  the categories first. */}
              <View style={{flexDirection:'row',justifyContent:'flex-end',marginBottom:8}}>
                <TouchableOpacity
                  onPress={() => fetchStockDetail(categoryDrill.purity, {
                    // v213.27: groupBy omitted so persisted pivot auto-applies.
                    product: categoryDrill.product,
                    articleType: categoryDrill.articleType,
                  })}
                  style={{backgroundColor:'#FFFFFF',borderRadius:14,paddingVertical:5,paddingHorizontal:11,borderWidth:1,borderColor:'#7E1B27',flexDirection:'row',alignItems:'center',gap:4}}
                  data-testid="show-all-stock-items-btn"
                  activeOpacity={0.7}
                >
                  <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>
                    All {totalItems} items
                  </Text>
                  <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>›</Text>
                </TouchableOpacity>
              </View>
              {categoryDrill.categories.map((c: any, i: number) => {
                const wtPct = totalWt > 0 ? ((c.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const amtPct = totalAmt > 0 ? ((c.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((c.count / totalItems) * 100).toFixed(1) : '0';
                const dmCarat = c.diamond_carat || 0;
                return (
                  <TouchableOpacity
                    key={i}
                    onPress={() => fetchStockDetail(categoryDrill.purity, {
                      // v213.27: groupBy omitted so persisted pivot auto-applies.
                      product: categoryDrill.product,
                      articleType: categoryDrill.articleType,
                      subCategory: c.category,
                    })}
                    activeOpacity={0.7}
                    style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}}
                    data-testid={`category-row-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>{c.category}</Text>
                      <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{c.count} items ({itemPct}%)  ›</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{c.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{wtPct}% of weight</Text>
                      </View>
                      {dmCarat > 0 && (
                        <View style={{alignItems:'center'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#7C3AED'}}>{dmCarat.toFixed(3)} ct</Text>
                          <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>diamond</Text>
                        </View>
                      )}
                      <View style={{alignItems:'flex-end'}}>
                        <DhValue value={`AED ${formatNum(c.net_amount)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{amtPct}% of amount</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {categoryDrill.categories.length === 0 && <Text style={s.tapHint}>No categories found</Text>}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
}

export function ProductDrillModal(props: any) {
  const { productDrill, setProductDrill, onClose, loadingProducts, canExport, downloading, downloadElapsed, handleProductsDownload, productGroupBy, setProductGroupBy, productSearch, setProductSearch, productSort, setProductSort, productSortDir, setProductSortDir, productTopMoversOnly, setProductTopMoversOnly, handleProductTap, handleGroupTap } = props;
    const totalWt = productDrill.products.reduce((s: number, p: any) => s + p.gross_wt, 0);
    const totalAmt = productDrill.products.reduce((s: number, p: any) => s + p.net_amount, 0);
    const totalItems = productDrill.products.reduce((s: number, p: any) => s + p.count, 0);
    const GB_LABEL: string = ({product:'product', supplier_name:'supplier', sub_brand:'sub-brand', collection:'collection', gender:'gender', category:'category', sub_category:'sub-category', metal_color:'metal colour'} as any)[productGroupBy] || 'item';
    const isProductGrouping = (productGroupBy || 'product') === 'product';
    const totalDmCarat = productDrill.products.reduce((s: number, p: any) => s + (p.diamond_carat || 0), 0);
    const headerTitle = productDrill.articleLabel
      ? `${productDrill.articleLabel} - ${productDrill.purity}`
      : `${productDrill.purity} Products`;
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setProductDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="product-drill-fullscreen">
          {/* Header */}
          <DrillModalHeader
            title={headerTitle}
            titleFontSize={16}
            titleNumberOfLines={1}
            onBack={() => setProductDrill(null)}
            onClose={onClose}
            backTestId="drill-back"
          />

          {/* Summary Cards */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#D4A017" label="Total Weight" value={`${totalWt.toFixed(3)} gm`} />
            <SummaryCard color="#1565C0" label="Total Amount"
              valueElement={<DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
            <SummaryCard color="#2E7D32" label="Total Items" value={totalItems.toLocaleString()} />
            {totalDmCarat > 0 && (
              <SummaryCard color="#7C3AED" label="Diamond Carat" value={`${totalDmCarat.toFixed(3)} ct`} />
            )}
          </View>

          {/* Product List */}
          {loadingProducts ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}} keyboardShouldPersistTaps="handled">
              {/* v213.10 (19/05/2026): Sort + Search + Top-Movers + Download
                  controls. All three filters are applied client-side for
                  instant feedback; the same state is passed to the backend
                  when the user taps Download PDF / Excel so the exported
                  file matches what they see. */}
              <View style={{backgroundColor:'#F8FAFC',borderRadius:10,padding:10,marginBottom:10,gap:8}} data-testid="products-controls">
                {/* Download row — gated behind the Permission Center export toggle */}
                {canExport && (
                <View style={{flexDirection:'row',gap:8}}>
                  <TouchableOpacity
                    onPress={() => handleProductsDownload('pdf')}
                    disabled={!!downloading}
                    style={{flex:1,backgroundColor:downloading==='pdf'?'#94A3B8':'#C04365',paddingVertical:10,borderRadius:8,alignItems:'center'}}
                    data-testid="products-export-pdf-btn"
                  >
                    <Text style={{color:'#fff',fontWeight:'700',fontSize:12}}>
                      {downloading==='pdf' ? `Generating... ${downloadElapsed}s` : '↓ Download PDF'}
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    onPress={() => handleProductsDownload('excel')}
                    disabled={!!downloading}
                    style={{flex:1,backgroundColor:downloading==='excel'?'#94A3B8':'#2E7D32',paddingVertical:10,borderRadius:8,alignItems:'center'}}
                    data-testid="products-export-excel-btn"
                  >
                    <Text style={{color:'#fff',fontWeight:'700',fontSize:12}}>
                      {downloading==='excel' ? `Generating... ${downloadElapsed}s` : '↓ Download Excel'}
                    </Text>
                  </TouchableOpacity>
                </View>
                )}
                {/* v213.15 (19/05/2026): Group-By tabs — same pivot options
                    as the Stock Drill modal. Switches the on-screen list
                    between per-product / per-supplier / per-collection /
                    etc., and forwards the choice to the backend on
                    download so the exported file matches. */}
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{gap:6,paddingVertical:2}} data-testid="products-group-by-row">
                  {([
                    ['product', 'By Product'],
                    ['supplier_name', 'By Supplier'],
                    ['sub_brand', 'By Sub-Brand'],
                    ['collection', 'By Collection'],
                    ['gender', 'By Gender'],
                    ['category', 'By Category'],
                    ['sub_category', 'By Sub-Category'],
                    ['metal_color', 'By Metal Color'],
                  ] as const).map(([key, label]) => {
                    const isActive = productGroupBy === key;
                    return (
                      <TouchableOpacity
                        key={key}
                        onPress={() => setProductGroupBy(key)}
                        style={{
                          paddingHorizontal:10,paddingVertical:6,borderRadius:14,
                          backgroundColor:isActive?'#C04365':'#fff',
                          borderWidth:1,borderColor:isActive?'#C04365':'#E5E7EB',
                        }}
                        data-testid={`products-group-by-${key}`}
                      >
                        <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                          {label}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                </ScrollView>
                {/* Search row */}
                <TextInput
                  value={productSearch}
                  onChangeText={setProductSearch}
                  placeholder="🔍 Filter products by name…"
                  placeholderTextColor="#94A3B8"
                  style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
                  data-testid="products-search-input"
                  autoCorrect={false}
                  autoCapitalize="characters"
                />
                {/* Sort + top-movers row */}
                <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
                  <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
                  {([
                    ['amount', 'Amount'],
                    ['weight', 'Weight'],
                    ['items', 'Items'],
                    ['name', 'Name'],
                  ] as const).map(([key, label]) => {
                    const isActive = productSort === key;
                    return (
                      <TouchableOpacity
                        key={key}
                        onPress={() => {
                          if (isActive) {
                            setProductSortDir(d => d === 'desc' ? 'asc' : 'desc');
                          } else {
                            setProductSort(key);
                            // Smart default: items/amount/weight default desc (biggest first);
                            // name defaults asc (A→Z).
                            setProductSortDir(key === 'name' ? 'asc' : 'desc');
                          }
                        }}
                        style={{
                          paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                          backgroundColor:isActive?'#1A1A2E':'#fff',
                          borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                        }}
                        data-testid={`products-sort-${key}`}
                      >
                        <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                          {label}{isActive ? (productSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                  <TouchableOpacity
                    onPress={() => setProductTopMoversOnly(v => !v)}
                    style={{
                      marginLeft:'auto',paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                      backgroundColor:productTopMoversOnly?'#0EA5E9':'#fff',
                      borderWidth:1,borderColor:productTopMoversOnly?'#0EA5E9':'#E5E7EB',
                    }}
                    data-testid="products-top-movers-toggle"
                  >
                    <Text style={{fontSize:10,fontWeight:'700',color:productTopMoversOnly?'#fff':'#475569'}}>
                      ⚡ Top 80%{productTopMoversOnly?' ✓':''}
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>
              <Text style={{fontSize:12,color:'#94A3B8',marginBottom:8,textAlign:'center'}}>{isProductGrouping ? 'Tap a product to see categories' : `Tap a ${GB_LABEL} to see its items`}</Text>
              {(() => {
                // v213.10: Compute the filtered + sorted product list.
                // Apply same logic as the backend export so the on-screen
                // list and the downloaded file are guaranteed identical.
                let list = [...productDrill.products];
                if (productSearch.trim()) {
                  const q = productSearch.trim().toUpperCase();
                  list = list.filter(p => (p.product || '').toUpperCase().includes(q));
                }
                const sortKey = {amount:'net_amount', weight:'gross_wt', items:'count', name:'product'}[productSort] || 'net_amount';
                list.sort((a, b) => {
                  const va = a[sortKey], vb = b[sortKey];
                  if (typeof va === 'string' || typeof vb === 'string') {
                    return (productSortDir === 'asc' ? 1 : -1) * String(va || '').localeCompare(String(vb || ''));
                  }
                  return (productSortDir === 'asc' ? 1 : -1) * (((vb || 0) - (va || 0)));
                });
                if (productTopMoversOnly && list.length) {
                  const allTotal = list.reduce((s, p) => s + (p.net_amount || 0), 0);
                  if (allTotal > 0) {
                    let cum = 0;
                    const kept: any[] = [];
                    for (const p of list) {
                      cum += (p.net_amount || 0);
                      kept.push(p);
                      if ((cum / allTotal) * 100 >= 80) break;
                    }
                    list = kept;
                  }
                }
                if (list.length === 0) {
                  return <Text style={s.tapHint}>{productSearch ? `No products match "${productSearch}"` : 'No products found'}</Text>;
                }
                return list.map((p: any, i: number) => {
                const wtPct = totalWt > 0 ? ((p.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const amtPct = totalAmt > 0 ? ((p.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((p.count / totalItems) * 100).toFixed(1) : '0';
                const dmCarat = p.diamond_carat || 0;
                return (
                  <TouchableOpacity key={i} activeOpacity={0.6} onPress={() => isProductGrouping ? handleProductTap(p.product, productDrill.purity, productDrill.articleType) : (handleGroupTap && handleGroupTap(productGroupBy, p.product, productDrill.purity, productDrill.articleType))} style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`product-row-${i}`}>
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <View style={{flexDirection:'row',alignItems:'center',flex:1}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={1}>{p.product}</Text>
                        <Text style={{fontSize:14,color:'#94A3B8',marginLeft:4}}>{'>'}</Text>
                      </View>
                      <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{p.count} items ({itemPct}%)</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{p.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{wtPct}% of weight</Text>
                      </View>
                      {dmCarat > 0 && (
                        <View style={{alignItems:'center'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#7C3AED'}}>{dmCarat.toFixed(3)} ct</Text>
                          <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>diamond</Text>
                        </View>
                      )}
                      <View style={{alignItems:'flex-end'}}>
                        <DhValue value={`AED ${formatNum(p.net_amount)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{amtPct}% of amount</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
                });
              })()}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
}

export function PurityDrillModal(props: any) {
  const { purityDrill, setPurityDrill, onClose, loadingPurity, handlePurityTap } = props;
    const totalAmt = purityDrill.purities.reduce((s: number, p: any) => s + p.net_amount, 0);
    const totalWt = purityDrill.purities.reduce((s: number, p: any) => s + p.gross_wt, 0);
    const totalItems = purityDrill.purities.reduce((s: number, p: any) => s + p.count, 0);
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setPurityDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="purity-drill-fullscreen">
          {/* Header */}
          <DrillModalHeader
            title={purityDrill.label}
            titleFontSize={18}
            titleNumberOfLines={1}
            onBack={() => setPurityDrill(null)}
            onClose={onClose}
            backTestId="purity-drill-back"
          />

          {/* Summary Cards */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#1565C0'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Amount</Text>
              <DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:16,fontWeight:'800',color:'#1565C0',marginTop:2}} />
            </View>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#D4A017'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Weight</Text>
              <Text style={{fontSize:16,fontWeight:'800',color:'#D4A017',marginTop:2}}>{totalWt.toFixed(3)} gm</Text>
            </View>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#2E7D32'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Items</Text>
              <Text style={{fontSize:16,fontWeight:'800',color:'#2E7D32',marginTop:2}}>{totalItems.toLocaleString()}</Text>
            </View>
          </View>

          {/* Purity List */}
          {loadingPurity ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:12}}>
              <Text style={{fontSize:12,color:'#94A3B8',marginBottom:8,textAlign:'center'}}>Tap a purity to see products</Text>
              {purityDrill.purities.map((p: any, i: number) => {
                const amtPct = totalAmt > 0 ? ((p.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const wtPct = totalWt > 0 ? ((p.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((p.count / totalItems) * 100).toFixed(1) : '0';
                return (
                  <TouchableOpacity
                    key={i}
                    activeOpacity={0.6}
                    onPress={() => handlePurityTap(p.purity, purityDrill.articleType)}
                    style={{backgroundColor:'#fff',borderRadius:12,padding:16,marginBottom:10,borderWidth:1,borderColor:'#E5E7EB'}}
                    data-testid={`purity-row-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
                      <View style={{flexDirection:'row',alignItems:'center'}}>
                        <View style={{backgroundColor:'#F0F7FF',borderRadius:8,paddingHorizontal:12,paddingVertical:6,marginRight:12}}>
                          <Text style={{fontSize:16,fontWeight:'800',color:'#1565C0'}}>{p.purity}</Text>
                        </View>
                        <View>
                          <DhValue value={`AED ${formatNum(p.net_amount)}`} style={{fontSize:14,fontWeight:'700',color:'#1A1A2E'}} />
                          <Text style={{fontSize:11,color:'#94A3B8',marginTop:2}}>{amtPct}% of amount</Text>
                        </View>
                      </View>
                      <Text style={{fontSize:14,color:'#94A3B8'}}>{'>'}</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:10,paddingTop:10,borderTopWidth:1,borderTopColor:'#F3F4F6'}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#D4A017'}}>{p.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>{wtPct}% of weight</Text>
                      </View>
                      <View style={{alignItems:'center'}}>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#2E7D32'}}>{p.count} items</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>{itemPct}%</Text>
                      </View>
                      <View style={{alignItems:'flex-end'}}>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#7C3AED'}}>{p.bills} bills</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>GP: {formatNum(p.profit)}</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {purityDrill.purities.length === 0 && <Text style={s.tapHint}>No purity data found</Text>}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
}

