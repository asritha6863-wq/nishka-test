import { api } from './api';

export type HrAccess = {
  employee_id: string; name: string; role: string; hr_roles: string[]; departments_headed: string[];
  is_admin: boolean; is_hr_manager: boolean; is_chairman: boolean; is_md: boolean; is_post_approver: boolean; is_internal_controller: boolean; is_recruiter: boolean; is_accountant?: boolean;
};

export const STATUS_LABEL: Record<string, string> = {
  draft: 'Draft', ic_review: 'With Internal Controller', chairman_review: 'With Chairman', returned: 'Returned',
  rejected: 'Rejected', cancelled: 'Cancelled', approved: 'Approved',
};
export const STATUS_COLOR: Record<string, string> = {
  draft: '#967E84', ic_review: '#FF9800', chairman_review: '#9C27B0', returned: '#F57C00',
  rejected: '#F44336', cancelled: '#607D8B', approved: '#4CAF50',
};

/** The server sends short plain messages in `detail`; show them as they are. */
export function errText(e: any, fallback = 'Something went wrong. Try again.'): string {
  const d = e?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d.length) return String(d[0]?.msg || fallback).replace(/^Value error, /, '');
  return fallback;
}

export const hrApi = {
  me: () => api.get<HrAccess>('/hr/access/me').then(r => r.data),
  accessList: () => api.get('/hr/access').then(r => r.data),
  accessSet: (employeeId: string, hr_roles: string[]) => api.put(`/hr/access/${employeeId}`, { hr_roles }).then(r => r.data),

  myDepartments: () => api.get('/hr/vacancies/my-departments').then(r => r.data.departments as string[]),
  vacancies: (params: Record<string, any>) => api.get('/hr/vacancies', { params }).then(r => r.data),
  vacancy: (id: string) => api.get(`/hr/vacancies/${id}`).then(r => r.data),
  createVacancy: (body: any) => api.post('/hr/vacancies', body).then(r => r.data),
  updateVacancy: (id: string, body: any) => api.put(`/hr/vacancies/${id}`, body).then(r => r.data),
  submitVacancy: (id: string) => api.post(`/hr/vacancies/${id}/submit`).then(r => r.data),
  cancelVacancy: (id: string, note?: string) => api.post(`/hr/vacancies/${id}/cancel`, { note }).then(r => r.data),
  icVerify: (id: string, body: any) => api.post(`/hr/vacancies/${id}/ic/verify`, body).then(r => r.data),
  icReturn: (id: string, note: string) => api.post(`/hr/vacancies/${id}/ic/return`, { note }).then(r => r.data),
  icReject: (id: string, note: string) => api.post(`/hr/vacancies/${id}/ic/reject`, { note }).then(r => r.data),
  chairmanApprove: (id: string, note?: string) => api.post(`/hr/vacancies/${id}/chairman/approve`, { note }).then(r => r.data),
  chairmanReturn: (id: string, note: string) => api.post(`/hr/vacancies/${id}/chairman/return`, { note }).then(r => r.data),
  chairmanReject: (id: string, note: string) => api.post(`/hr/vacancies/${id}/chairman/reject`, { note }).then(r => r.data),
  jobs: (params?: Record<string, any>) => api.get('/hr/jobs', { params }).then(r => r.data),
};

export const STAGE_LABEL: Record<string, string> = {
  applied: 'Applied', shortlisted: 'Shortlisted', invited: 'Invited', interviewing: 'Interviewing', offered: 'Offered', joined: 'Joined', rejected: 'Rejected', withdrawn: 'Withdrawn',
  on_hold: 'On hold',
};
export const STAGE_COLOR: Record<string, string> = {
  applied: '#2196F3', shortlisted: '#4CAF50', invited: '#9C27B0', interviewing: '#FF9800', offered: '#00897B', joined: '#2E7D32', rejected: '#F44336', withdrawn: '#78909C',
  on_hold: '#8D6E63',
};
// stages from which HR may still put a candidate on hold or reject them (keep in step with ACTIVE_STAGES in backend/helpers/hr_candidate_status.py)
export const ACTIVE_STAGES = ['applied', 'shortlisted', 'invited', 'interviewing', 'offered'];

export const recruitApi = {
  candidates: (params: Record<string, any>) => api.get('/hr/candidates', { params }).then(r => r.data),
  candidate: (id: string) => api.get(`/hr/candidates/${id}`).then(r => r.data),
  editCandidate: (id: string, body: any) => api.put(`/hr/candidates/${id}`, body).then(r => r.data),
  setStage: (id: string, stage: string, note?: string) => api.post(`/hr/candidates/${id}/stage`, { stage, note }).then(r => r.data),
  rejectReasons: () => api.get('/hr/recruitment/reject-reasons').then(r => r.data.reasons as { code: string; label: string }[]),
  reject: (id: string, reason_code: string, note: string) => api.post(`/hr/candidates/${id}/reject`, { reason_code, note }).then(r => r.data),
  hold: (id: string, note: string) => api.post(`/hr/candidates/${id}/hold`, { note }).then(r => r.data),
  resume: (id: string, note?: string) => api.post(`/hr/candidates/${id}/resume`, { note }).then(r => r.data),
  setPool: (id: string, in_pool: boolean, note?: string) => api.post(`/hr/candidates/${id}/talent-pool`, { in_pool, note }).then(r => r.data),
  cvUrl: (id: string) => `${api.defaults.baseURL}/hr/candidates/${id}/cv`,
  upload: (fd: FormData) => api.post('/hr/candidates/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 300000 }).then(r => r.data),
  talentPool: (params: Record<string, any>) => api.get('/hr/talent-pool', { params }).then(r => r.data),
  ranking: (jobId: string, include_rejected = false) => api.get(`/hr/jobs/${jobId}/ranking`, { params: { include_rejected } }).then(r => r.data),
  setWeights: (jobId: string, w: any) => api.put(`/hr/jobs/${jobId}/weights`, w).then(r => r.data),
  jobStatus: (jobId: string, status: string) => api.post(`/hr/jobs/${jobId}/status`, { status }).then(r => r.data),
  // HR checks an approved job (title, location, description) and publishes it to the careers site
  editJob: (jobId: string, body: { title?: string; location?: string; description?: string; chairman_interview?: boolean }) => api.put(`/hr/jobs/${jobId}`, body).then(r => r.data),
  publishJob: (jobId: string) => api.post(`/hr/jobs/${jobId}/publish`).then(r => r.data),
  matches: (jobId: string) => api.get(`/hr/jobs/${jobId}/matches`).then(r => r.data),
  addMatch: (jobId: string, cid: string) => api.post(`/hr/jobs/${jobId}/matches/${cid}/add`).then(r => r.data),
  job: (jobId: string) => api.get(`/hr/jobs/${jobId}`).then(r => r.data),
  templates: (params?: Record<string, any>) => api.get('/hr/position-templates', { params }).then(r => r.data.items as any[]),
  createTemplate: (b: any) => api.post('/hr/position-templates', b).then(r => r.data),
  updateTemplate: (id: string, b: any) => api.put(`/hr/position-templates/${id}`, b).then(r => r.data),
  templateActive: (id: string, active: boolean) => api.post(`/hr/position-templates/${id}/active`, { active }).then(r => r.data),
};
export const hiringApi = {
  invite: (id: string, note?: string) => api.post(`/hr/candidates/${id}/invite`, { note }).then(r => r.data),
  portal: (id: string) => api.get(`/hr/candidates/${id}/portal`).then(r => r.data),
  messages: (id: string) => api.get(`/hr/candidates/${id}/messages`).then(r => r.data.messages as any[]),
  sendMessage: (id: string, text: string) => api.post(`/hr/candidates/${id}/messages`, { text }).then(r => r.data.messages as any[]),
  reviewDocument: (id: string, docId: string, decision: 'approve' | 'reupload', remark?: string) =>
    api.post(`/hr/candidates/${id}/documents/${docId}/review`, { decision, remark }).then(r => r.data),
  docUrl: (id: string, docId: string) => `${api.defaults.baseURL}/hr/candidates/${id}/documents/${docId}`,
  startInterviews: (id: string) => api.post(`/hr/candidates/${id}/interviews/start`).then(r => r.data),
  rounds: (id: string) => api.get(`/hr/candidates/${id}/interviews`).then(r => r.data.rounds as any[]),
  schedule: (iid: string, body: any) => api.put(`/hr/interviews/${iid}/schedule`, body).then(r => r.data),
  departmentHeads: () => api.get('/hr/interviewers/department-heads').then(r => r.data.items as { employee_id: string; name: string; department: string }[]),
  hrStaff: () => api.get('/hr/interviewers/hr-staff').then(r => r.data.items as { employee_id: string; name: string; department: string }[]),
  nextStepOptions: (iid: string) => api.get(`/hr/interviews/${iid}/next-step-options`).then(r => r.data as { steps: { key: string; label: string }[]; department_head: any[]; chairman: any[]; md: any[] }),
  confirmNextStep: (iid: string, step: string, person?: string | null, note?: string) => api.post(`/hr/interviews/${iid}/next-step`, { step, person: person || null, note }).then(r => r.data),
  chairmanRound: (id: string, action: 'add' | 'skip', note?: string) => api.post(`/hr/candidates/${id}/chairman-round`, { action, note }).then(r => r.data),
  interviewRanking: (jobId: string) => api.get(`/hr/jobs/${jobId}/interview-ranking`).then(r => r.data as { items: any[]; total: number }),
  setInterviewer: (iid: string, employee_id: string | null) => api.put(`/hr/interviews/${iid}/interviewer`, { employee_id }).then(r => r.data),
  decide: (iid: string, action: string, note: string) => api.post(`/hr/interviews/${iid}/decide`, { action, note }).then(r => r.data),
  myInterviews: () => api.get('/hr/my-interviews').then(r => r.data),
  interview: (iid: string) => api.get(`/hr/interviews/${iid}`).then(r => r.data),
  interviewCvUrl: (iid: string) => `${api.defaults.baseURL}/hr/interviews/${iid}/cv`,
  submitEval: (iid: string, body: any) => api.post(`/hr/interviews/${iid}/submit`, body).then(r => r.data),
  makeOffer: (id: string, body: any) => api.post(`/hr/candidates/${id}/offer`, body).then(r => r.data),
  approveOffer: (id: string) => api.post(`/hr/candidates/${id}/offer/approve`).then(r => r.data),
  returnOffer: (id: string, note: string) => api.post(`/hr/candidates/${id}/offer/return`, { note }).then(r => r.data),
  offerLetterUrl: (id: string) => `${api.defaults.baseURL}/hr/candidates/${id}/offer/letter`,
  signedUrl: (id: string) => `${api.defaults.baseURL}/hr/candidates/${id}/offer/signed`,
  verifySigned: (id: string) => api.post(`/hr/candidates/${id}/offer/verify-signed`).then(r => r.data),
  join: (id: string, body: any) => api.post(`/hr/candidates/${id}/join`, body).then(r => r.data),
};
export const peopleApi = {
  meta: () => api.get('/hr/employees/meta').then(r => r.data),
  list: (params: Record<string, any>) => api.get('/hr/employees', { params }).then(r => r.data),
  get: (code: string) => api.get(`/hr/employees/${code}`).then(r => r.data),
  create: (b: any) => api.post('/hr/employees', b).then(r => r.data),
  update: (code: string, b: any) => api.put(`/hr/employees/${code}`, b).then(r => r.data),
  leave: (code: string, b: any) => api.post(`/hr/employees/${code}/leave`, b).then(r => r.data),
  createLogin: (code: string, employee_id: string) => api.post(`/hr/employees/${code}/login`, { employee_id }).then(r => r.data),
  linkLogin: (code: string, employee_id: string) => api.post(`/hr/employees/${code}/login/link`, { employee_id }).then(r => r.data),
  resend: (code: string) => api.post(`/hr/employees/${code}/login/resend`).then(r => r.data),
  resetPassword: (code: string) => api.post(`/hr/employees/${code}/login/reset-password`).then(r => r.data),
  myRecord: () => api.get('/hr/my/employee-record').then(r => r.data),
  tree: () => api.get('/hr/org/tree').then(r => r.data),
  createPost: (b: any) => api.post('/hr/org/posts', b).then(r => r.data),
  updatePost: (id: string, b: any) => api.put(`/hr/org/posts/${id}`, b).then(r => r.data),
  postActive: (id: string, active: boolean) => api.post(`/hr/org/posts/${id}/active`, { active }).then(r => r.data),
  assign: (b: any) => api.post('/hr/org/assignments', b).then(r => r.data),
  assignments: (params?: Record<string, any>) => api.get('/hr/org/assignments', { params }).then(r => r.data),
  approve: (id: string, note?: string) => api.post(`/hr/org/assignments/${id}/approve`, { note }).then(r => r.data),
  reject: (id: string, note: string) => api.post(`/hr/org/assignments/${id}/reject`, { note }).then(r => r.data),
  endAssignment: (id: string, note?: string) => api.post(`/hr/org/assignments/${id}/end`, { note }).then(r => r.data),
};
/** Step 5: onboarding, probation, induction and L&D. */
const ob = (code: string) => `/hr/onboarding/${code}`;
export const onboardingApi = {
  list: (params?: Record<string, any>) => api.get('/hr/onboarding', { params }).then(r => r.data),
  mine: () => api.get('/hr/my/onboarding').then(r => r.data),
  get: (code: string) => api.get(ob(code)).then(r => r.data),
  start: (code: string) => api.post(ob(code) + '/start').then(r => r.data),
  tick: (code: string, id: string, done: boolean, note?: string) => api.post(ob(code) + `/checklist/${id}`, { done, note }).then(r => r.data),
  addTask: (code: string, title: string, owner: string) => api.post(ob(code) + '/checklist', { title, owner }).then(r => r.data),
  verify: (code: string, id: string, verified: boolean, note?: string) => api.post(ob(code) + `/induction/${id}/verify`, { verified, note }).then(r => r.data),
  submit: (code: string) => api.post(ob(code) + '/induction/submit').then(r => r.data),
  decideInduction: (code: string, approve: boolean, note?: string) => api.post(ob(code) + '/induction/decide', { approve, note }).then(r => r.data),
  refer: (code: string, topic: string, pass_mark: number, due_date?: string) => api.post(ob(code) + '/lnd', { topic, pass_mark, due_date: due_date || null }).then(r => r.data),
  marks: (code: string, id: string, marks: number) => api.post(ob(code) + `/lnd/${id}/marks`, { marks }).then(r => r.data),
  probation: (code: string, outcome: string, months?: number, note?: string) => api.post(ob(code) + '/probation/decide', { outcome, months, note }).then(r => r.data),
};

/** Step 6: company assets. */
export const assetsApi = {
  meta: () => api.get('/hr/assets/meta').then(r => r.data),
  list: (params?: Record<string, any>) => api.get('/hr/assets', { params }).then(r => r.data),
  mine: () => api.get('/hr/my/assets').then(r => r.data),
  create: (b: any) => api.post('/hr/assets', b).then(r => r.data),
  issue: (tag: string, employee_code: string) => api.post(`/hr/assets/${tag}/issue`, { employee_code }).then(r => r.data),
  acknowledge: (tag: string) => api.post(`/hr/assets/${tag}/acknowledge`).then(r => r.data),
  giveBack: (tag: string, condition: string, note?: string) => api.post(`/hr/assets/${tag}/return`, { condition, note }).then(r => r.data),
  lost: (tag: string, note: string) => api.post(`/hr/assets/${tag}/lost`, { note }).then(r => r.data),
  retire: (tag: string, note: string) => api.post(`/hr/assets/${tag}/retire`, { note }).then(r => r.data),
};

/** Step 7: complaints. Only the person who raised it, the HR Manager(s) and the Admin can open one. */
export const complaintsApi = {
  meta: () => api.get('/hr/complaints/meta').then(r => r.data),
  mine: () => api.get('/hr/my/complaints').then(r => r.data),
  all: (status?: string) => api.get('/hr/complaints', { params: status ? { status } : {} }).then(r => r.data),
  get: (code: string) => api.get(`/hr/complaints/${code}`).then(r => r.data),
  raise: (b: any) => api.post('/hr/complaints', b).then(r => r.data),
  message: (code: string, text: string) => api.post(`/hr/complaints/${code}/messages`, { text }).then(r => r.data),
  setStatus: (code: string, status: string, note?: string) => api.post(`/hr/complaints/${code}/status`, { status, note }).then(r => r.data),
  reopen: (code: string, text: string) => api.post(`/hr/complaints/${code}/reopen`, { text }).then(r => r.data),
};

/** Step 9 (the parts the app did not have): exits with clearance, and intern conversion. */
export const exitsApi = {
  list: (status?: string) => api.get('/hr/exits', { params: status ? { status } : {} }).then(r => r.data),
  get: (id: string) => api.get(`/hr/exits/${id}`).then(r => r.data),
  raise: (b: any) => api.post('/hr/exits', b).then(r => r.data),
  decide: (id: string, approve: boolean, last_day?: string, note?: string) => api.post(`/hr/exits/${id}/decide`, { approve, last_day: last_day || null, note }).then(r => r.data),
  sign: (id: string, item: string, done: boolean, note?: string) => api.post(`/hr/exits/${id}/clear/${item}`, { done, note }).then(r => r.data),
  withdraw: (id: string) => api.post(`/hr/exits/${id}/withdraw`).then(r => r.data),
  complete: (id: string) => api.post(`/hr/exits/${id}/complete`).then(r => r.data),
  convert: (code: string, joining_date: string, designation?: string) => api.post(`/hr/employees/${code}/convert`, { joining_date, designation }).then(r => r.data),
};
