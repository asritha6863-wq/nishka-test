import axios from 'axios';
import Constants from 'expo-constants';

const BACKEND_URL = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;

export const api = axios.create({
  baseURL: `${BACKEND_URL}/api`,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Auth API
export const authAPI = {
  login: (employee_id: string, password: string) => 
    api.post('/login', { employee_id, password }),
};

// User API
export const userAPI = {
  createUser: (userData: any) => api.post('/users', userData),
  getAllUsers: () => api.get('/users'),
  getUser: (employee_id: string) => api.get(`/users/${employee_id}`),
  getTeamMembers: (manager_id: string) => api.get(`/users/manager/${manager_id}`),
};

// Assessment API
export const assessmentAPI = {
  createAssessment: (data: any) => api.post('/assessments', data),
  getEmployeeAssessments: (employee_id: string) => 
    api.get(`/assessments/employee/${employee_id}`),
  getTeamAssessments: (manager_id: string) => 
    api.get(`/assessments/manager/${manager_id}`),
  getAllAssessments: () => api.get('/assessments'),
  updateAssessment: (id: string, data: any) => 
    api.put(`/assessments/${id}`, data),
  submitAssessment: (id: string) => 
    api.post(`/assessments/${id}/submit`),
  reviewAssessment: (id: string, reviewer_id: string, data: any) => 
    api.post(`/assessments/${id}/review?reviewer_id=${reviewer_id}`, data),
};

// Dashboard API
export const dashboardAPI = {
  getEmployeeDashboard: (employee_id: string) => 
    api.get(`/dashboard/employee/${employee_id}`),
  getManagerDashboard: (manager_id: string) => 
    api.get(`/dashboard/manager/${manager_id}`),
  getHRDashboard: () => api.get('/dashboard/hr'),
};

// Reports API
export const reportsAPI = {
  getAnnualReport: (employee_id: string, year: number) => 
    api.get(`/reports/annual/${employee_id}?year=${year}`),
};