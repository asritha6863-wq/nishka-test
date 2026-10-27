import React from 'react';
import { useNavigate } from 'react-router-dom';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, useAsync, Empty } from '../ui';
import { money, fmtDateTime, qty } from '../format';

export default function Grns() {
  const nav = useNavigate();
  const { data, loading } = useAsync(() => get('/api/procurement/grns?limit=500'), []);
  return (
    <>
      <PageHeader eyebrow="Receiving" title="Goods receipts" sub="Every delivery posted against a purchase order. Posting a GRN books stock into the receiving store." />
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="grn-table" rows={data?.grns || []} rowKey={(g) => g.grn_id} onRow={(g) => nav(`/purchase-orders/${g.po_id}`)} empty={<Empty title="No goods received yet" hint="Open an issued purchase order and use “Receive goods”." />} cols={[
            { h: 'GRN', render: (g) => <span className="num font-bold">{g.number}</span> },
            { h: 'PO', render: (g) => <span className="num">{g.po_number}</span> },
            { h: 'Supplier', key: 'supplier_name' },
            { h: 'Store', key: 'branch' },
            { h: 'Received', render: (g) => fmtDateTime(g.received_at) },
            { h: 'By', render: (g) => g.received_by?.name },
            { h: 'Delivery note', render: (g) => g.delivery_note_no || '—' },
            { h: 'Lines', right: true, render: (g) => g.lines.length },
            { h: 'Units', right: true, render: (g) => qty(g.lines.reduce((s, l) => s + l.received_qty, 0)) },
            { h: 'Value', right: true, render: (g) => money(g.total_value) },
          ]} />
        )}
      </Card>
    </>
  );
}
