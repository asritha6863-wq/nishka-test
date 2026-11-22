import React from 'react';
import { useCanDownload } from '../store/authStore';

// pt.576 — renders its children only for people allowed to download PDF / Excel / CSV files.
export const DownloadOnly = ({ children, allow = false }: { children: React.ReactNode; allow?: boolean }) =>
  (useCanDownload() || allow ? <>{children}</> : null);
