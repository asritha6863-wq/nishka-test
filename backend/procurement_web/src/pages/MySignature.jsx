import React from 'react';
import { useAuth } from '../auth';
import { Card, PageHeader, Notice } from '../ui';
import { SignatureCard } from '../components/SignatureCard';

/* pt.345 — My signature: draw / upload the signature printed in the Prepared / Checked / Approved box on PO PDFs */
export default function MySignature() {
  const { me } = useAuth();
  if (!me?.employee_id) return null;
  return (
    <>
      <PageHeader eyebrow="Profile" title="My signature" sub="Printed in your box on purchase-order PDFs — Prepared by, Checked and Verified by, or Approved by." />
      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <Card title={`${me.name} · ${me.employee_id}`} className="rise" testId="my-signature-card">
          <SignatureCard employeeId={me.employee_id} />
        </Card>
        <div className="space-y-3">
          <Notice tone="info" testId="my-signature-help">A purchase order can only be <b>issued</b> or <b>e-mailed</b> to the supplier once all three signature boxes have a signature on file. Sign once here — every PO that names you prints it automatically.</Notice>
          <Card title="Tips" className="rise rise-1" testId="my-signature-tips">
            <ul className="text-[13px] text-ink/70 space-y-1.5 list-disc pl-5">
              <li><b>Draw</b> with the mouse, a finger on a touch screen, or a stylus — sign large, it is shrunk to fit the box.</li>
              <li><b>Upload</b> a photo of your signature on white paper (PNG / JPG, max 2 MB) — the white background is made transparent automatically.</li>
              <li>You can replace it any time; the new signature prints on PDFs generated from then on.</li>
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
