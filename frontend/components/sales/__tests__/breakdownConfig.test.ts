import { getBreakdownConfig } from '../breakdownConfig';

// salesShared is stubbed via jest.config moduleNameMapper so this pure logic
// test runs without React Native.

// Representative KPI snapshot exercising every breakdown type / branch.
const kpi: any = {
  turnover_net: 1000000, gold_turnover: 700000, studded_turnover: 300000,
  total_sales: 1000000,
  gold_purity_breakdown: {
    '22K': { net_amount: 500000, gross_wt: 1000, making_profit: 50000, making_profit_pct: 10, discount: 2000, discount_pct: 0.4 },
    '18K': { net_amount: 200000, gross_wt: 400, making_profit: 20000, making_profit_pct: 9, discount: 1000, discount_pct: 0.5 },
    'OTHER': { net_amount: 999999, gross_wt: 9999 },
  },
  total_gold_weight: 1400,
  avg_turnover: 50000, avg_gold_turnover: 35000, avg_studded_turnover: 15000,
  avg_weight: 70, avg_gjw_weight: 50, avg_gcgb_weight: 20,
  studded_breakdown: { 'Diamond Jewellery': 200000, 'Precious Stone': 100000 },
  diamond_silver_value: 300000,
  avg_studded_breakdown: { 'Diamond Jewellery': 10000, 'Precious Stone': 5000 }, avg_studded: 15000,
  gross_profit: 150000, gold_gross_profit: 100000, gold_making_profit: 90000, gold_stone_profit: 10000, diamond_profit: 50000,
  studded_profit_breakdown: { 'Diamond Jewellery': { profit: 30000, discount: 1000, special_discount_pct: 5, special_discount_label: 'PROMO', net_discount_pct: 2, net_amount: 200000 } },
  studded_purity_breakdown: { 'VS': { net_amount: 100000, profit: 20000, discount: 500, discount_pct: 0.5 } },
  total_bills: 100, gold_bills: 70, studded_bills: 30, total_returns: 5,
  avg_bills: 5, avg_gold_bills: 3.5, avg_studded_bills: 1.5,
  gold_making_discount: {
    available: true,
    combined: { discount_pct: 32.5, discount_aed: 50000 },
    by_article: { GJW: { discount_pct: 30, discount_aed: 30000, tier: 'amber' }, GCGB: { discount_pct: 55, discount_aed: 20000, tier: 'red' } },
    by_branch: [{ branch: 'KARAMA', discount_pct: 28, discount_aed: 25000, tier: 'green' }],
    thresholds: { green: 30, amber: 50 },
  },
};

const TYPES = ['turnover', 'avg_turnover', 'gold_wt', 'avg_gold_wt', 'studded',
  'avg_studded', 'profit', 'profit_margin', 'bills', 'avg_bills', 'gold_discount'];

describe('getBreakdownConfig — null / guard handling', () => {
  it('returns null when type is empty', () => expect(getBreakdownConfig('', kpi)).toBeNull());
  it('returns null when kpi is missing', () => expect(getBreakdownConfig('turnover', null)).toBeNull());
  it('returns null for an unknown type', () => expect(getBreakdownConfig('nope', kpi)).toBeNull());
});

describe('getBreakdownConfig — snapshots lock the KPI→breakdown math', () => {
  TYPES.forEach((t) => {
    it(`matches snapshot for "${t}"`, () => {
      expect(getBreakdownConfig(t, kpi)).toMatchSnapshot();
    });
  });
});

describe('getBreakdownConfig — key computed values', () => {
  it('turnover: total + gold % and excludes the OTHER purity bucket', () => {
    const c: any = getBreakdownConfig('turnover', kpi);
    expect(c.totalDisplay).toBe('AED 1.00M');
    expect(c.items[0]).toMatchObject({ name: 'Gold Turnover', pct: '70.0' });
    // gold purity rows are indented, sorted desc by net_amount, OTHER removed
    const purityRows = c.items.filter((i: any) => i.indent);
    expect(purityRows.map((r: any) => r.name.trim())).toEqual(['22K', '18K']);
    expect(c.items.some((i: any) => i.name.includes('OTHER'))).toBe(false);
  });

  it('gold_wt: rows carry drillPurity keys, sorted by weight, OTHER removed', () => {
    const c: any = getBreakdownConfig('gold_wt', kpi);
    expect(c.items.map((i: any) => i.drillPurity)).toEqual(['22K', '18K']);
    expect(c.items[0]).toMatchObject({ pct: '71.4' }); // 1000 / 1400
    expect(c.items.some((i: any) => i.drillPurity === 'OTHER')).toBe(false);
  });

  it('studded: maps article names to drill codes and uses studded total as denominator', () => {
    const c: any = getBreakdownConfig('studded', kpi);
    expect(c.items[0]).toMatchObject({ name: 'Diamond Jewellery', drillStuddedArticle: 'DJW', pct: '66.7' });
  });

  it('profit: embeds the gold + studded purity tables', () => {
    const c: any = getBreakdownConfig('profit', kpi);
    const tables = c.items.filter((i: any) => i.type === 'purity_table').map((i: any) => i.tableType);
    expect(tables).toEqual(['gold', 'studded_article', 'studded']);
  });

  it('profit_margin: overall = gross_profit / total_sales', () => {
    const c: any = getBreakdownConfig('profit_margin', kpi);
    expect(c.totalDisplay).toBe('15.0%');
  });

  it('bills: returns are excluded from the net total but shown as a row', () => {
    const c: any = getBreakdownConfig('bills', kpi);
    expect(c.totalDisplay).toBe('100');
    expect(c.items.find((i: any) => i.name.startsWith('Returns')).pct).toBe('4.8'); // 5 / 105
  });

  it('gold_discount: tier colours match thresholds (green/amber/red)', () => {
    const c: any = getBreakdownConfig('gold_discount', kpi);
    expect(c.totalDisplay).toBe('32.5%');
    const byName = Object.fromEntries(c.items.map((i: any) => [i.name, i.color]));
    expect(byName['GJW — Gold Jewellery']).toBe('#B45309'); // amber
    expect(byName['GCGB — Coins & Bars']).toBe('#B91C1C');  // red
    expect(byName['Branch · KARAMA']).toBe('#15803D');      // green
  });

  it('gold_discount: friendly message when data unavailable', () => {
    const c: any = getBreakdownConfig('gold_discount', { gold_making_discount: { available: false } });
    expect(c.totalDisplay).toBe('Not available for this period');
  });
});
