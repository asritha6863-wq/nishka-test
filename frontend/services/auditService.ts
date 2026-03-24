import { api } from './api';
import { getCurrentLocation } from '../components/LocationGate';

/**
 * Send an audit log entry with GPS coordinates.
 * Called on every significant user action (login, form submit, ticket create, etc.)
 */
export async function logAudit(employeeId: string, action: string, details: string = '') {
  try {
    const location = getCurrentLocation();
    await api.post('/audit-log', {
      employee_id: employeeId,
      action,
      details,
      latitude: location?.latitude || null,
      longitude: location?.longitude || null,
    });
  } catch (error) {
    // Silent fail - audit logging should not block user actions
    console.log('Audit log failed:', error);
  }
}
