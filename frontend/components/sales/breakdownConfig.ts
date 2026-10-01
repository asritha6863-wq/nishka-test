import { formatNum } from './salesShared';

export function getBreakdownConfig(type: string, kpi: any, branchGoldPurity?: any, branchBreakdown?: any[]) {
  if (!type || !kpi) return null;
  const pct = (val: number, total: number) => total > 0 ? ((val/total)*100).toFixed(1) : '0.0';
  switch(type) {
    case 'turnover': {
      const goldPurityItems = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .sort((a: any, b: any) => (b[1]?.net_amount||0) - (a[1]?.net_amount||0))
            .filter(([k]: [string, any]) => k !== 'OTHER')
            .map(([purityKey, val]: [string, any]) => ({
              name: `  ${purityKey}`, display: `AED ${formatNum(val?.net_amount||0)}`, pct: pct(val?.net_amount||0, kpi.gold_turnover||0), indent: true
            }))
        : [];
      // pt.43 — Coins & Bars (GCGB) turnover line + "of which 24K / 22K".
      const coinsTurnover = kpi.coins_turnover || 0;
      const cpb = kpi.coins_purity_breakdown || {};
      const coinsTurnoverItems = coinsTurnover > 0 ? [
        {name:'Coins & Bars (GCGB)', display:`AED ${formatNum(coinsTurnover)}`, pct: pct(coinsTurnover, kpi.turnover_net||0)},
        ...(cpb['24K']?.net_amount ? [{name:'  of which 24K', display:`AED ${formatNum(cpb['24K'].net_amount)}`, pct: pct(cpb['24K'].net_amount, coinsTurnover), indent: true}] : []),
        ...(cpb['22K']?.net_amount ? [{name:'  of which 22K', display:`AED ${formatNum(cpb['22K'].net_amount)}`, pct: pct(cpb['22K'].net_amount, coinsTurnover), indent: true}] : []),
      ] : [];
      return {
        title: 'Turnover Breakdown', totalLabel: 'Total Turnover (Net)',
        totalDisplay: `AED ${formatNum(kpi.turnover_net||0)}`,
        items: [
          {name:'Gold Turnover', display:`AED ${formatNum(kpi.gold_turnover||0)}`, pct: pct(kpi.gold_turnover||0, kpi.turnover_net||0)},
          ...goldPurityItems,
          ...coinsTurnoverItems,
          {name:'Studded Turnover', display:`AED ${formatNum(kpi.studded_turnover||0)}`, pct: pct(kpi.studded_turnover||0, kpi.turnover_net||0)},
        ]
      };
    }
    case 'avg_turnover':
      return {
        title: 'Avg Turnover/Day', totalLabel: 'Avg Turnover/Day',
        totalDisplay: `AED ${formatNum(kpi.avg_turnover||0)}`,
        items: [
          {name:'Avg Gold Turnover', display:`AED ${formatNum(kpi.avg_gold_turnover||0)}`, pct: pct(kpi.avg_gold_turnover||0, kpi.avg_turnover||0)},
          {name:'Avg Studded Turnover', display:`AED ${formatNum(kpi.avg_studded_turnover||0)}`, pct: pct(kpi.avg_studded_turnover||0, kpi.avg_turnover||0)},
        ]
      };
    case 'gold_wt': {
      const purityItems = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .sort((a: any, b: any) => (b[1]?.gross_wt||0) - (a[1]?.gross_wt||0))
            .filter(([k]: [string, any]) => k !== 'OTHER')
            .map(([purityKey, val]: [string, any]) => ({
              name: purityKey, display: `${(val?.gross_wt||0).toFixed(3)} gm`, pct: pct(val?.gross_wt||0, kpi.total_gold_weight||0), drillPurity: purityKey
            }))
        : [];
      // pt.43 — Coins & Bars (GCGB) weight line + "of which 24K / 22K".
      const coinsWeight = kpi.coins_weight || 0;
      const cpbW = kpi.coins_purity_breakdown || {};
      const coinsWeightItems = coinsWeight > 0 ? [
        {name:'Coins & Bars (GCGB)', display:`${coinsWeight.toFixed(3)} gm`, pct: pct(coinsWeight, kpi.total_gold_weight||0)},
        ...(cpbW['24K']?.gross_wt ? [{name:'  of which 24K', display:`${cpbW['24K'].gross_wt.toFixed(3)} gm`, pct: pct(cpbW['24K'].gross_wt, coinsWeight), indent: true}] : []),
        ...(cpbW['22K']?.gross_wt ? [{name:'  of which 22K', display:`${cpbW['22K'].gross_wt.toFixed(3)} gm`, pct: pct(cpbW['22K'].gross_wt, coinsWeight), indent: true}] : []),
      ] : [];
      // pt.252 — silver grams are reported separately (excluded from the gold total).
      const silverWeightItems = (kpi.silver_weight || 0) > 0 ? [
        {name:'Silver (Ag) — not in gold total', display:`${(kpi.silver_weight||0).toFixed(3)} gm`, pct: 0},
      ] : [];
      return {
        title: 'Gold Weight Breakdown', totalLabel: 'Total Gold Gross Weight',
        totalDisplay: `${(kpi.total_gold_weight||0).toFixed(3)} gm`,
        items: [...purityItems, ...coinsWeightItems, ...silverWeightItems]
      };
    }
    case 'avg_gold_wt':
      return {
        title: 'Avg Gold Weight/Day', totalLabel: 'Avg Gold Weight/Day',
        totalDisplay: `${(kpi.avg_weight||0).toFixed(3)} gm`,
        items: [
          {name:'Avg Gold Jewellery', display:`${(kpi.avg_gjw_weight||0).toFixed(3)} gm`, pct: pct(kpi.avg_gjw_weight||0, kpi.avg_weight||0)},
          {name:'Avg Gold Coins & Bars', display:`${(kpi.avg_gcgb_weight||0).toFixed(3)} gm`, pct: pct(kpi.avg_gcgb_weight||0, kpi.avg_weight||0)},
        ]
      };
    case 'studded': {
      const STUDDED_ARTICLE_MAP: Record<string,string> = {'Diamond Jewellery':'DJW','Precious Stone':'PRJW','Uncut Diamond':'UDJW','Platinum Jewellery':'PTJW'};
      const items = kpi.studded_breakdown ? Object.entries(kpi.studded_breakdown).sort((a:any,b:any) => b[1]-a[1]).map(([name, val]: [string, any]) => ({
        name, display:`AED ${formatNum(val)}`, pct: pct(val, kpi.diamond_silver_value||0), drillStuddedArticle: STUDDED_ARTICLE_MAP[name] || undefined
      })) : [];
      return {
        title: 'Studded Breakdown', totalLabel: 'Total Studded',
        totalDisplay: `AED ${formatNum(kpi.diamond_silver_value||0)}`, items
      };
    }
    case 'avg_studded': {
      const items = kpi.avg_studded_breakdown ? Object.entries(kpi.avg_studded_breakdown).sort((a:any,b:any) => b[1]-a[1]).map(([name, val]: [string, any]) => ({
        name:`Avg ${name}`, display:`AED ${formatNum(val)}`, pct: pct(val, kpi.avg_studded||0)
      })) : [];
      return {
        title: 'Avg Studded/Day', totalLabel: 'Avg Studded/Day',
        totalDisplay: `AED ${formatNum(kpi.avg_studded||0)}`, items
      };
    }
    case 'profit': {
      // Build gold purity table data (22K, 18K, 24K rows with columns)
      const goldPurityTable = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .filter(([_, v]: [string, any]) => v.net_amount > 0)
            .sort((a: any, b: any) => (b[1].net_amount || 0) - (a[1].net_amount || 0))
            .map(([purity, v]: [string, any]) => ({
              purity,
              making_profit: v.making_profit || 0,
              stone_profit: v.stone_profit || 0,
              total_profit: (v.total_profit != null ? v.total_profit : ((v.making_profit || 0) + (v.stone_profit || 0))),
              making_pct: v.making_profit_pct || 0,
              gp_pct: (v.gp_pct != null ? v.gp_pct : (v.net_amount > 0 ? (((v.making_profit || 0) + (v.stone_profit || 0)) / v.net_amount) * 100 : 0)),
              gp_tier: v.gp_tier || null,
              net_amount: v.net_amount || 0,
              discount: v.discount || 0,
              discount_pct: v.discount_pct || 0,
            }))
        : [];
      // Build studded profit sub-items from breakdown (now objects with making/discount)
      const studdedArticleTable = kpi.studded_profit_breakdown
        ? Object.entries(kpi.studded_profit_breakdown)
            .filter(([_, v]: [string, any]) => (typeof v === 'object' ? v.net_amount > 0 : v > 0))
            .sort((a: any, b: any) => {
              const aProfit = typeof a[1] === 'object' ? (a[1].profit || 0) : a[1];
              const bProfit = typeof b[1] === 'object' ? (b[1].profit || 0) : b[1];
              return bProfit - aProfit;
            })
            .map(([name, val]: [string, any]) => {
              if (typeof val === 'object') {
                return { purity: name, profit: val.profit || 0, discount: val.discount || 0, special_pct: val.special_discount_pct || 0, special_label: val.special_discount_label || '-', net_discount_pct: val.net_discount_pct || 0 };
              }
              return { purity: name, profit: val, discount: 0, special_pct: 0, special_label: '-', net_discount_pct: 0 };
            })
        : [];
      // Build studded purity table data
      const studdedPurityTable = kpi.studded_purity_breakdown
        ? Object.entries(kpi.studded_purity_breakdown)
            .filter(([_, v]: [string, any]) => v.net_amount > 0)
            .sort((a: any, b: any) => (b[1].profit || 0) - (a[1].profit || 0))
            .map(([purity, v]: [string, any]) => ({
              purity,
              profit: v.profit || 0,
              discount: v.discount || 0,
              discount_pct: v.discount_pct || 0,
            }))
        : [];
      // pt.111 — Per-branch Gold GP tables (only when 2+ branches; with a
      // single branch the combined table above already IS that branch).
      const branchGpItems: any[] = [];
      const _bgp = branchGoldPurity || {};
      const _branchNames = Object.keys(_bgp).sort();
      if (_branchNames.length > 1) {
        for (const bn of _branchNames) {
          const purs = _bgp[bn] || {};
          const rows = Object.entries(purs)
            .filter(([k, v]: [string, any]) => k !== 'OTHER' && (v?.net_amount || 0) > 0)
            .sort((a: any, b: any) => ((b[1] as any).net_amount || 0) - ((a[1] as any).net_amount || 0))
            .map(([purity, v]: [string, any]) => ({
              purity,
              making_profit: v.making_profit || 0,
              stone_profit: v.stone_profit || 0,
              total_profit: (v.total_profit != null ? v.total_profit : ((v.making_profit || 0) + (v.stone_profit || 0))),
              making_pct: v.making_profit_pct || 0,
              gp_pct: (v.gp_pct != null ? v.gp_pct : (v.net_amount > 0 ? (((v.making_profit || 0) + (v.stone_profit || 0)) / v.net_amount) * 100 : 0)),
              gp_tier: v.gp_tier || null,
              net_amount: v.net_amount || 0,
              discount: v.discount || 0,
              discount_pct: v.discount_pct || 0,
            }));
          if (rows.length === 0) continue;
          const brTotal = rows.reduce((s: number, r: any) => s + (r.total_profit || 0), 0);
          branchGpItems.push({name: bn, display: `AED ${formatNum(brTotal)}`, pct: pct(brTotal, kpi.gross_profit || 0)});
          branchGpItems.push({type: 'purity_table', tableType: 'gold', data: rows, name: `_branch_gold_${bn}_`});
        }
        if (branchGpItems.length > 0) branchGpItems.unshift({type: 'section', name: 'Gold GP by Branch'});
      }
      return {
        title: 'Gross Profit Breakdown', totalLabel: 'Total Gross Profit',
        totalDisplay: `AED ${formatNum(kpi.gross_profit||0)}`,
        items: [
          {name:'Gold Gross Profit', display:`AED ${formatNum(kpi.gold_gross_profit||kpi.gold_making_profit||0)}`, pct: pct(kpi.gold_gross_profit||kpi.gold_making_profit||0, kpi.gross_profit||0)},
          {name:'  Making Profit', display:`AED ${formatNum(kpi.gold_making_profit||0)}`, pct: pct(kpi.gold_making_profit||0, kpi.gold_gross_profit||kpi.gold_making_profit||0), indent: true},
          ...(goldPurityTable.length > 0 ? [{type: 'purity_table', tableType: 'gold', data: goldPurityTable, name: '_gold_table_'}] : []),
          // pt.304 — month-over-month Gold GP % per karat (fetched by the KaratTrend component)
          ...(goldPurityTable.length > 0 ? [{type: 'karat_trend', name: '_karat_trend_'}] : []),
          ...(kpi.gold_stone_profit ? [{name:'  Stone Profit', display:`AED ${formatNum(kpi.gold_stone_profit||0)}`, pct: pct(kpi.gold_stone_profit||0, kpi.gold_gross_profit||kpi.gold_making_profit||0), indent: true}] : []),
          {name:'Studded Profit', display:`AED ${formatNum(kpi.diamond_profit||0)}`, pct: pct(kpi.diamond_profit||0, kpi.gross_profit||0)},
          ...(studdedArticleTable.length > 0 ? [{type: 'purity_table', tableType: 'studded_article', data: studdedArticleTable, name: '_studded_article_table_'}] : []),
          ...(studdedPurityTable.length > 0 ? [{type: 'purity_table', tableType: 'studded', data: studdedPurityTable, name: '_studded_table_'}] : []),
          // pt.252 — silver GP = Profit column (net − total cost), shown on its own line
          ...((kpi.silver_profit || kpi.silver_turnover) ? [{name:'Silver Profit', display:`AED ${formatNum(kpi.silver_profit||0)}`, pct: pct(kpi.silver_profit||0, kpi.gross_profit||0)}] : []),
          ...branchGpItems,
        ]
      };
    }
    // pt.272 — Silver Split View: Silver vs Gold headline + SJW/SCSB + purity + per-store slices.
    case 'silver': {
      const split = kpi.silver_split || {};
      const goldT = kpi.gold_turnover || 0, silverT = kpi.silver_turnover || 0;
      const goldW = kpi.total_gold_weight || 0, silverW = kpi.silver_weight || 0;
      const goldP = kpi.gold_gross_profit || kpi.gold_making_profit || 0, silverP = kpi.silver_profit || 0;
      const items: any[] = [
        {type: 'section', name: 'Silver vs Gold — Turnover (Net)'},
        {name: 'Gold', display: `AED ${formatNum(goldT)}`, pct: pct(goldT, goldT + silverT)},
        {name: 'Silver', display: `AED ${formatNum(silverT)}`, pct: pct(silverT, goldT + silverT)},
        {type: 'section', name: 'Silver vs Gold — Weight'},
        {name: 'Gold Gross Wt', display: `${goldW.toFixed(3)} gm`, pct: pct(goldW, goldW + silverW)},
        {name: 'Silver Wt', display: `${silverW.toFixed(3)} gm`, pct: pct(silverW, goldW + silverW)},
        {type: 'section', name: 'Silver vs Gold — Gross Profit'},
        {name: 'Gold GP', display: `AED ${formatNum(goldP)}`, pct: pct(goldP, goldP + silverP)},
        {name: 'Silver GP', display: `AED ${formatNum(silverP)}${silverT > 0 ? ` (${(silverP / silverT * 100).toFixed(1)}%)` : ''}`, pct: pct(silverP, goldP + silverP)},
      ];
      const byArticle: any[] = split.by_article || [];
      if (byArticle.length) {
        items.push({type: 'section', name: 'Silver by Article'});
        for (const a of byArticle) {
          items.push({name: `${a.label} (${a.key})`, display: `AED ${formatNum(a.net_amount)}`, pct: pct(a.net_amount, silverT)});
          items.push({name: `  ${a.gross_wt.toFixed(3)} gm · ${a.bills} bills · GP ${a.gp_pct.toFixed(1)}%`, display: `AED ${formatNum(a.profit)}`, indent: true});
        }
      }
      const byPurity: any[] = (split.by_purity || []).filter((p: any) => p.key !== 'UNSPECIFIED' || (split.by_purity || []).length === 1);
      if (byPurity.length) {
        items.push({type: 'section', name: 'Silver by Purity'});
        for (const p of byPurity) {
          items.push({name: p.key === 'UNSPECIFIED' ? 'Unspecified' : p.key, display: `AED ${formatNum(p.net_amount)}`, pct: pct(p.net_amount, silverT)});
          items.push({name: `  ${p.gross_wt.toFixed(3)} gm · ${p.bills} bills`, display: `GP AED ${formatNum(p.profit)}`, indent: true});
        }
      }
      const stores: any[] = (branchBreakdown || []).filter((b: any) => (b.silver_wt || 0) > 0 || (b.silver_profit || 0) > 0);
      if (stores.length > 1) {
        items.push({type: 'section', name: 'Silver by Store'});
        for (const b of stores.sort((x: any, y: any) => (y.silver_wt || 0) - (x.silver_wt || 0))) {
          items.push({name: b.branch || b.name || '—', display: `${(b.silver_wt || 0).toFixed(3)} gm`, pct: pct(b.silver_wt || 0, silverW)});
          items.push({name: '  Silver GP', display: `AED ${formatNum(b.silver_profit || 0)}`, indent: true});
        }
      }
      return {
        title: 'Silver Split View', totalLabel: 'Silver Turnover (Net)',
        totalDisplay: `AED ${formatNum(silverT)}`,
        items,
      };
    }
    case 'profit_margin': {
      const overallMargin = kpi.total_sales > 0 ? ((kpi.gross_profit||0)/(kpi.total_sales)*100) : 0;
      const goldMargin = kpi.gold_turnover > 0 ? ((kpi.gold_gross_profit||kpi.gold_making_profit||0)/(kpi.gold_turnover)*100) : 0;
      const studdedMargin = kpi.studded_turnover > 0 ? ((kpi.diamond_profit||0)/(kpi.studded_turnover)*100) : 0;
      return {
        title: 'Gross Margin Breakdown', totalLabel: 'Overall Gross Margin',
        totalDisplay: `${overallMargin.toFixed(1)}%`,
        items: [
          {name:'Gold Gross Margin', display:`${goldMargin.toFixed(1)}%`, pct: pct(goldMargin, overallMargin)},
          {name:'Studded Gross Margin', display:`${studdedMargin.toFixed(1)}%`, pct: pct(studdedMargin, overallMargin)},
          ...((kpi.silver_turnover||0) > 0 ? [{name:'Silver Gross Margin', display:`${(((kpi.silver_profit||0)/kpi.silver_turnover)*100).toFixed(1)}%`, pct: pct(((kpi.silver_profit||0)/kpi.silver_turnover)*100, overallMargin)}] : []),
        ]
      };
    }
    case 'bills':
      return {
        title: 'Bills Breakdown (net of returns)', totalLabel: 'Total Bills (net)',
        totalDisplay: `${kpi.total_bills||0}`,
        items: [
          {name:'Gold Bills', display:`${kpi.gold_bills||0}`, pct: pct(kpi.gold_bills||0, kpi.total_bills||0)},
          {name:'Studded Bills', display:`${kpi.studded_bills||0}`, pct: pct(kpi.studded_bills||0, kpi.total_bills||0)},
          {name:'Returns (excluded)', display:`${kpi.total_returns||0}`, pct: pct(kpi.total_returns||0, (kpi.total_bills||0)+(kpi.total_returns||0))},
        ]
      };
    case 'avg_bills':
      return {
        title: 'Avg Bills/Day', totalLabel: 'Avg Bills/Day',
        totalDisplay: `${formatNum(kpi.avg_bills||0)}`,
        items: [
          {name:'Avg Gold Bills', display:`${formatNum(kpi.avg_gold_bills||0)}`, pct: pct(kpi.avg_gold_bills||0, kpi.avg_bills||0)},
          {name:'Avg Studded Bills', display:`${formatNum(kpi.avg_studded_bills||0)}`, pct: pct(kpi.avg_studded_bills||0, kpi.avg_bills||0)},
        ]
      };
    // v212.0 (16/05/2026): Gold Making Discount drill-down — surfaces the
    // combined % + GJW vs GCGB split + per-branch breakdown the user asked
    // for. Tier colour on the % cells matches the PDF (green ≤30% / amber
    // 30-50% / red ≥50%) so the mobile and PDF views tell the same story.
    case 'gold_discount': {
      const gmd = kpi.gold_making_discount || {};
      if (!gmd.available) {
        return {
          title: 'Gold Making Discount', totalLabel: 'Status',
          totalDisplay: 'Not available for this period',
          items: [
            {name:'No "Making Amt." data found', display:'Re-upload the gold-sales Excel', pct: 0},
          ]
        };
      }
      const combined = gmd.combined || {};
      const gjw = (gmd.by_article && gmd.by_article.GJW) || {};
      const gcgb = (gmd.by_article && gmd.by_article.GCGB) || {};
      const tierColor = (t: string) => t === 'red' ? '#B91C1C' : t === 'amber' ? '#B45309' : '#15803D';
      const items: any[] = [
        {name: 'GJW — Gold Jewellery',
         display: `${(gjw.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(gjw.discount_aed||0)}`,
         pct: pct(gjw.discount_aed||0, combined.discount_aed||0),
         color: tierColor(gjw.tier || 'amber')},
        {name: 'GCGB — Coins & Bars',
         display: `${(gcgb.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(gcgb.discount_aed||0)}`,
         pct: pct(gcgb.discount_aed||0, combined.discount_aed||0),
         color: tierColor(gcgb.tier || 'amber')},
      ];
      (gmd.by_branch || []).forEach((b: any) => {
        items.push({
          name: `Branch · ${b.branch}`,
          display: `${(b.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(b.discount_aed||0)}`,
          pct: pct(b.discount_aed||0, combined.discount_aed||0),
          color: tierColor(b.tier || 'amber'),
        });
      });
      return {
        title: 'Gold Making Discount',
        totalLabel: `Discount % (${gmd.thresholds?.green ?? 30}% / ${gmd.thresholds?.amber ?? 50}% thresholds)`,
        totalDisplay: `${(combined.discount_pct ?? 0).toFixed(1)}%`,
        items,
      };
    }
    default: return null;
  }
}
