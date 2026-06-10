/**
 * Date formatting utilities for Nishka One
 * All dates displayed in DD/MM/YYYY format as per UAE standards
 */

/**
 * Format a date string or Date object to DD/MM/YYYY format
 * @param dateInput - Date string, Date object, or undefined
 * @returns Formatted date string in DD/MM/YYYY format, or empty string if invalid
 */
export const formatDateDDMMYYYY = (dateInput?: string | Date | null): string => {
  if (!dateInput) return '';
  
  try {
    const date = typeof dateInput === 'string' ? new Date(dateInput) : dateInput;
    if (isNaN(date.getTime())) return '';
    
    const day = date.getDate().toString().padStart(2, '0');
    const month = (date.getMonth() + 1).toString().padStart(2, '0');
    const year = date.getFullYear();
    
    return `${day}/${month}/${year}`;
  } catch {
    return '';
  }
};

/**
 * Format a date string or Date object to DD/MM/YYYY HH:mm format,
 * ALWAYS rendered in UAE time (Asia/Dubai, UTC+4).
 *
 * Backend timestamps are stored in UTC (BSON dates, naive ISO strings, or
 * "+00:00" strings). We normalise to UTC when no offset is present, then
 * render the wall-clock in Asia/Dubai. This is idempotent: a value already
 * carrying "+04:00" is respected (no double shift).
 * @param dateInput - Date string, Date object, or undefined
 * @returns Formatted date-time string in UAE time, or empty string if invalid
 */
export const formatDateTimeDDMMYYYY = (dateInput?: string | Date | null): string => {
  const d = toDateAssumeUTC(dateInput);
  if (!d) return '';
  return formatPartsUAE(d, true);
};

const UAE_TIME_ZONE = 'Asia/Dubai';

/**
 * Parse a datetime input into a Date. If the input is an ISO string WITH a
 * time component but WITHOUT a timezone offset, it is treated as UTC (that's
 * how the backend stores naive timestamps). Date-only strings ("YYYY-MM-DD")
 * are NOT shifted — they are calendar dates, handled by isoToDisplayDate.
 */
const toDateAssumeUTC = (dateInput?: string | Date | null): Date | null => {
  if (!dateInput) return null;
  if (dateInput instanceof Date) return isNaN(dateInput.getTime()) ? null : dateInput;
  let s = String(dateInput).trim();
  if (!s) return null;
  const hasTime = /\d{1,2}:\d{2}/.test(s);
  const hasTz = /(Z|[+-]\d{2}:?\d{2})$/.test(s);
  if (hasTime && !hasTz) s = s.replace(' ', 'T') + 'Z'; // naive → UTC
  const d = new Date(s);
  return isNaN(d.getTime()) ? null : d;
};

/** Render a Date as DD/MM/YYYY (+ HH:MM when withTime) in Asia/Dubai time. */
const formatPartsUAE = (d: Date, withTime: boolean): string => {
  try {
    const fmt = new Intl.DateTimeFormat('en-GB', {
      timeZone: UAE_TIME_ZONE,
      day: '2-digit', month: '2-digit', year: 'numeric',
      ...(withTime ? { hour: '2-digit', minute: '2-digit', hour12: false } : {}),
    });
    const p: Record<string, string> = {};
    for (const part of fmt.formatToParts(d)) p[part.type] = part.value;
    const date = `${p.day}/${p.month}/${p.year}`;
    if (!withTime) return date;
    const hh = p.hour === '24' ? '00' : p.hour; // normalise midnight
    return `${date} ${hh}:${p.minute}`;
  } catch {
    return '';
  }
};

/**
 * Parse a DD/MM/YYYY formatted string to Date object
 * @param dateStr - Date string in DD/MM/YYYY format
 * @returns Date object or null if invalid
 */
export const parseDDMMYYYY = (dateStr: string): Date | null => {
  if (!dateStr) return null;
  
  const parts = dateStr.split('/');
  if (parts.length !== 3) return null;
  
  const day = parseInt(parts[0], 10);
  const month = parseInt(parts[1], 10) - 1; // JS months are 0-indexed
  const year = parseInt(parts[2], 10);
  
  if (isNaN(day) || isNaN(month) || isNaN(year)) return null;
  
  const date = new Date(year, month, day);
  return isNaN(date.getTime()) ? null : date;
};

/**
 * Convert DD/MM/YYYY to ISO format (YYYY-MM-DD) for API calls
 * @param dateStr - Date string in DD/MM/YYYY format
 * @returns ISO date string (YYYY-MM-DD) or empty string if invalid
 */
export const ddmmyyyyToISO = (dateStr: string): string => {
  const date = parseDDMMYYYY(dateStr);
  if (!date) return '';
  
  const year = date.getFullYear();
  const month = (date.getMonth() + 1).toString().padStart(2, '0');
  const day = date.getDate().toString().padStart(2, '0');
  
  return `${year}-${month}-${day}`;
};

/**
 * Get today's date in DD/MM/YYYY format
 */
export const getTodayDDMMYYYY = (): string => {
  return formatDateDDMMYYYY(new Date());
};

/**
 * Convert ISO date string (YYYY-MM-DD) directly to DD/MM/YYYY display format
 * Pure string manipulation - no timezone issues
 */
export const isoToDisplayDate = (isoDate?: string | null): string => {
  if (!isoDate || isoDate.length < 10) return isoDate || '';
  const [year, month, day] = isoDate.substring(0, 10).split('-');
  if (!year || !month || !day) return isoDate;
  return `${day}/${month}/${year}`;
};

/**
 * Convert an ISO datetime string (YYYY-MM-DDTHH:MM...) directly to
 * DD/MM/YYYY HH:MM display format. Pure string manipulation — no Date
 * re-parse, so the clock time is never timezone-shifted.
 */
export const isoToDisplayDateTime = (isoDate?: string | null): string => {
  if (!isoDate) return '';
  const s = String(isoDate).trim();
  // Datetime (has a time component) → render the wall-clock in UAE time.
  if (/\d{1,2}:\d{2}/.test(s)) return formatDateTimeDDMMYYYY(s);
  // Date-only ("YYYY-MM-DD") → pure string, no timezone shift (calendar date).
  return isoToDisplayDate(s);
};

/**
 * Format a date for display with day name: "Mon 13/04/2026"
 */
export const formatDateWithDay = (dateInput?: string | Date | null): string => {
  if (!dateInput) return '';
  try {
    const date = typeof dateInput === 'string' ? new Date(dateInput) : dateInput;
    if (isNaN(date.getTime())) return '';
    const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const day = date.getDate().toString().padStart(2, '0');
    const month = (date.getMonth() + 1).toString().padStart(2, '0');
    const year = date.getFullYear();
    return `${days[date.getDay()]} ${day}/${month}/${year}`;
  } catch {
    return '';
  }
};

export default {
  formatDateDDMMYYYY,
  formatDateTimeDDMMYYYY,
  parseDDMMYYYY,
  ddmmyyyyToISO,
  getTodayDDMMYYYY,
};

// Short aliases matching the backend `helpers/date_format.py` / portal
// `util-datefmt.js` API so all three layers use the same vocabulary.
export const fmtDate = formatDateDDMMYYYY;
export const fmtDateTime = formatDateTimeDDMMYYYY;
export function fmtDateRange(
  from?: string | Date | null,
  to?: string | Date | null,
): string {
  const a = formatDateDDMMYYYY(from);
  const b = formatDateDDMMYYYY(to);
  if (a && b && a === b) return a;
  if (a && b) return `${a} — ${b}`;
  return a || b;
}

// v213.16 (19/05/2026): Long form for titles / cover pages.
// `19 May 2026` — preferred when the date is the headline.
const _MONTHS_LONG = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
export function fmtDateLong(dateInput?: string | Date | null): string {
  if (!dateInput) return '';
  try {
    const d = typeof dateInput === 'string' ? new Date(dateInput) : dateInput;
    if (isNaN(d.getTime())) return '';
    return `${d.getDate().toString().padStart(2, '0')} ${_MONTHS_LONG[d.getMonth()]} ${d.getFullYear()}`;
  } catch {
    return '';
  }
}

// `May 2026` — for monthly report headings (day-less).
export function fmtMonth(year: number, month: number): string {
  if (!(month >= 1 && month <= 12)) return String(year);
  return `${_MONTHS_LONG[month - 1]} ${year}`;
}
