# Support Tickets Module - Architecture Design
## Nishka One IT Helpdesk System

**Version**: 1.0
**Date**: March 19, 2026
**Module**: Support Tickets (Phase 1 - MVP)

---

## 1. Overview

A comprehensive IT Helpdesk system for Nishka Jewellery retail operations, enabling store staff to raise tickets for IT/operational issues and track resolution.

### 1.1 User Roles & Permissions

| Role | Permissions |
|------|-------------|
| **Store Manager** | Raise tickets, view own store tickets, add comments, confirm resolution |
| **Store Director** | Approve/reject tickets, view store tickets, escalate |
| **IT Engineer** | View assigned tickets, update status, resolve tickets, add comments |
| **IT Manager** | Assign tickets, reassign, view all tickets, manage engineers, reports |
| **Admin/Director** | Full access, all reports, SLA configuration, system settings |

### 1.2 Ticket Lifecycle

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│  OPEN ──► PENDING_APPROVAL ──► APPROVED ──► ASSIGNED            │
│    │              │                             │                │
│    │         REJECTED                           ▼                │
│    │                                       IN_PROGRESS           │
│    │                                            │                │
│    │                                   ┌────────┴────────┐       │
│    │                                   ▼                 ▼       │
│    │                            WAITING_USER        ESCALATED    │
│    │                                   │                 │       │
│    │                                   └────────┬────────┘       │
│    │                                            ▼                │
│    │                                        RESOLVED             │
│    │                                            │                │
│    │                                            ▼                │
│    └────────────────────────────────────► CLOSED                 │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Ticket Categories & Types (50+)

### 2.1 Category Structure

```
TICKET_CATEGORIES = {
    "pos_billing": {
        "name": "POS & Billing",
        "icon": "card-outline",
        "color": "#E91E63",
        "types": [
            {"code": "POS001", "name": "POS not starting", "priority": "critical"},
            {"code": "POS002", "name": "Invoice printing error", "priority": "high"},
            {"code": "POS003", "name": "Invoice editing request", "priority": "medium"},
            {"code": "POS004", "name": "Barcode scanning failure", "priority": "high"},
            {"code": "POS005", "name": "Cash drawer issue", "priority": "high"},
            {"code": "POS006", "name": "POS login issue", "priority": "high"},
            {"code": "POS007", "name": "POS slowdown", "priority": "medium"},
            {"code": "POS008", "name": "Payment terminal error", "priority": "critical"},
            {"code": "POS009", "name": "Card payment failure", "priority": "critical"},
            {"code": "POS010", "name": "Receipt not printing", "priority": "high"}
        ]
    },
    "hardware": {
        "name": "Hardware",
        "icon": "hardware-chip-outline",
        "color": "#FF9800",
        "types": [
            {"code": "HW001", "name": "Printer failure", "priority": "high"},
            {"code": "HW002", "name": "Scanner failure", "priority": "high"},
            {"code": "HW003", "name": "Weighing scale not responding", "priority": "high"},
            {"code": "HW004", "name": "Cash counter display issue", "priority": "medium"},
            {"code": "HW005", "name": "CCTV offline", "priority": "critical"},
            {"code": "HW006", "name": "Biometric machine error", "priority": "medium"},
            {"code": "HW007", "name": "Router/Network device issue", "priority": "critical"},
            {"code": "HW008", "name": "UPS/Power backup failure", "priority": "high"},
            {"code": "HW009", "name": "Monitor display issue", "priority": "medium"},
            {"code": "HW010", "name": "Keyboard/Mouse not working", "priority": "low"}
        ]
    },
    "software": {
        "name": "Software & ERP",
        "icon": "code-outline",
        "color": "#2196F3",
        "types": [
            {"code": "SW001", "name": "ERP login issue", "priority": "high"},
            {"code": "SW002", "name": "Stock mismatch in system", "priority": "high"},
            {"code": "SW003", "name": "Purchase entry error", "priority": "medium"},
            {"code": "SW004", "name": "Gold rate update issue", "priority": "high"},
            {"code": "SW005", "name": "Discount configuration issue", "priority": "medium"},
            {"code": "SW006", "name": "Report generation error", "priority": "medium"},
            {"code": "SW007", "name": "User account locked", "priority": "high"},
            {"code": "SW008", "name": "Permission/Access issue", "priority": "medium"},
            {"code": "SW009", "name": "Data sync failure", "priority": "high"},
            {"code": "SW010", "name": "Software update required", "priority": "low"}
        ]
    },
    "inventory": {
        "name": "Inventory",
        "icon": "cube-outline",
        "color": "#4CAF50",
        "types": [
            {"code": "INV001", "name": "Stock correction request", "priority": "medium"},
            {"code": "INV002", "name": "Item tagging issue", "priority": "medium"},
            {"code": "INV003", "name": "Barcode label request", "priority": "low"},
            {"code": "INV004", "name": "Transfer mismatch", "priority": "high"},
            {"code": "INV005", "name": "Physical stock discrepancy", "priority": "high"},
            {"code": "INV006", "name": "Item not found in system", "priority": "medium"},
            {"code": "INV007", "name": "Duplicate item entry", "priority": "medium"},
            {"code": "INV008", "name": "Category mapping error", "priority": "low"}
        ]
    },
    "finance": {
        "name": "Finance & Compliance",
        "icon": "cash-outline",
        "color": "#9C27B0",
        "types": [
            {"code": "FIN001", "name": "VAT invoice correction", "priority": "high"},
            {"code": "FIN002", "name": "Credit note request", "priority": "medium"},
            {"code": "FIN003", "name": "Audit data request", "priority": "medium"},
            {"code": "FIN004", "name": "GST export issue", "priority": "high"},
            {"code": "FIN005", "name": "Payment gateway issue", "priority": "critical"},
            {"code": "FIN006", "name": "Bank reconciliation error", "priority": "medium"},
            {"code": "FIN007", "name": "Tax calculation error", "priority": "high"},
            {"code": "FIN008", "name": "Financial report discrepancy", "priority": "medium"}
        ]
    },
    "operations": {
        "name": "Store Operations",
        "icon": "storefront-outline",
        "color": "#795548",
        "types": [
            {"code": "OPS001", "name": "Display light not working", "priority": "medium"},
            {"code": "OPS002", "name": "AC/HVAC issue", "priority": "medium"},
            {"code": "OPS003", "name": "Store internet down", "priority": "critical"},
            {"code": "OPS004", "name": "Staff device setup", "priority": "low"},
            {"code": "OPS005", "name": "New POS setup request", "priority": "medium"},
            {"code": "OPS006", "name": "Branch network installation", "priority": "high"},
            {"code": "OPS007", "name": "Security system issue", "priority": "critical"},
            {"code": "OPS008", "name": "Telephone/Intercom issue", "priority": "low"},
            {"code": "OPS009", "name": "Safe/Vault issue", "priority": "critical"},
            {"code": "OPS010", "name": "Fire alarm system issue", "priority": "critical"}
        ]
    }
}
```

### 2.2 Priority Levels

| Priority | Response Time | Resolution Time | Color |
|----------|--------------|-----------------|-------|
| **Critical** | 30 mins | 2 hours | Red (#EF4444) |
| **High** | 1 hour | 6 hours | Orange (#F97316) |
| **Medium** | 4 hours | 24 hours | Yellow (#EAB308) |
| **Low** | 8 hours | 48 hours | Blue (#3B82F6) |

---

## 3. Database Schema (MongoDB Collections)

### 3.1 tickets

```javascript
{
  "ticket_id": "TKT-2026-00001",           // Auto-generated
  "ticket_number": "TKT-2026-00001",
  "title": "POS not starting at counter 2",
  "description": "POS machine at counter 2 shows black screen after power on",
  "category": "pos_billing",
  "type_code": "POS001",
  "type_name": "POS not starting",
  "priority": "critical",                   // critical, high, medium, low
  "status": "open",                         // See lifecycle above
  
  // Location
  "store_id": "STORE-DXB-001",
  "store_name": "Dubai Mall Store",
  "branch_id": "BR001",
  
  // Device (if applicable)
  "device_id": "DEV-POS-004",
  "device_name": "POS Counter 2",
  "device_type": "pos",
  
  // People
  "created_by": "MGR001",                   // Store Manager
  "created_by_name": "Ahmed Store Manager",
  "approved_by": "DIR001",                  // Store Director
  "approved_by_name": "Mohammed Director",
  "approved_at": "2026-03-19T10:30:00Z",
  "assigned_to": "IT001",                   // IT Engineer
  "assigned_to_name": "Ravi IT Engineer",
  "assigned_by": "ITMGR001",                // IT Manager
  "assigned_at": "2026-03-19T10:35:00Z",
  
  // SLA Tracking
  "sla_response_due": "2026-03-19T10:30:00Z",
  "sla_resolution_due": "2026-03-19T12:00:00Z",
  "sla_breached": false,
  "escalation_level": 0,                    // 0-4
  
  // Timestamps
  "created_at": "2026-03-19T10:00:00Z",
  "updated_at": "2026-03-19T10:35:00Z",
  "first_response_at": "2026-03-19T10:20:00Z",
  "resolved_at": null,
  "closed_at": null,
  
  // Resolution
  "resolution_notes": "",
  "root_cause": "",
  "store_confirmed": false,
  "store_confirmed_at": null,
  "store_feedback": "",
  "store_rating": null,                     // 1-5 stars
  
  // Attachments
  "attachments": [
    {
      "attachment_id": "ATT001",
      "file_name": "pos_error.jpg",
      "file_url": "/uploads/tickets/TKT-2026-00001/pos_error.jpg",
      "file_type": "image/jpeg",
      "file_size": 245000,
      "uploaded_by": "MGR001",
      "uploaded_at": "2026-03-19T10:00:00Z"
    }
  ],
  
  // Tags for quick filtering
  "tags": ["urgent", "pos", "dubai-mall"],
  
  // AI Fields (Phase 4)
  "ai_category_suggestion": null,
  "ai_priority_suggestion": null,
  "ai_similar_tickets": []
}
```

### 3.2 ticket_comments

```javascript
{
  "comment_id": "CMT-001",
  "ticket_id": "TKT-2026-00001",
  "comment": "Checked remotely, seems like power supply issue",
  "comment_type": "update",                 // update, resolution, escalation, system
  "created_by": "IT001",
  "created_by_name": "Ravi IT Engineer",
  "created_by_role": "it_engineer",
  "is_internal": false,                     // Internal notes not visible to store
  "attachments": [],
  "created_at": "2026-03-19T10:20:00Z"
}
```

### 3.3 ticket_activity_log

```javascript
{
  "log_id": "LOG-001",
  "ticket_id": "TKT-2026-00001",
  "action": "status_changed",               // created, status_changed, assigned, escalated, commented
  "old_value": "open",
  "new_value": "assigned",
  "performed_by": "ITMGR001",
  "performed_by_name": "IT Manager",
  "details": "Assigned to Ravi IT Engineer",
  "created_at": "2026-03-19T10:35:00Z"
}
```

### 3.4 ticket_types (Master Data)

```javascript
{
  "type_code": "POS001",
  "type_name": "POS not starting",
  "category": "pos_billing",
  "default_priority": "critical",
  "description": "POS machine fails to start or boot",
  "sla_response_hours": 0.5,
  "sla_resolution_hours": 2,
  "requires_approval": true,
  "auto_assign_team": "it_hardware",
  "checklist": [
    "Check power connection",
    "Check if UPS is working",
    "Try restarting the machine"
  ],
  "is_active": true
}
```

### 3.5 it_engineers

```javascript
{
  "engineer_id": "IT001",
  "employee_id": "IT001",
  "name": "Ravi Kumar",
  "email": "ravi@nishka.com",
  "phone": "+971501234567",
  "specializations": ["hardware", "pos_billing", "network"],
  "assigned_stores": ["STORE-DXB-001", "STORE-DXB-002"],
  "current_tickets": 3,
  "max_tickets": 10,
  "is_available": true,
  "status": "active",                       // active, on_leave, busy
  "performance": {
    "total_resolved": 156,
    "avg_resolution_time_hours": 4.2,
    "satisfaction_rating": 4.5
  }
}
```

---

## 4. API Endpoints

### 4.1 Ticket Management

| Method | Endpoint | Description | Roles |
|--------|----------|-------------|-------|
| POST | `/api/tickets` | Create new ticket | Store Manager |
| GET | `/api/tickets` | List tickets (filtered) | All |
| GET | `/api/tickets/{ticket_id}` | Get ticket details | All |
| PUT | `/api/tickets/{ticket_id}` | Update ticket | IT Engineer, IT Manager |
| DELETE | `/api/tickets/{ticket_id}` | Delete ticket | Admin only |

### 4.2 Ticket Workflow

| Method | Endpoint | Description | Roles |
|--------|----------|-------------|-------|
| POST | `/api/tickets/{id}/approve` | Approve ticket | Store Director |
| POST | `/api/tickets/{id}/reject` | Reject ticket | Store Director |
| POST | `/api/tickets/{id}/assign` | Assign to engineer | IT Manager |
| POST | `/api/tickets/{id}/start` | Start working | IT Engineer |
| POST | `/api/tickets/{id}/resolve` | Mark resolved | IT Engineer |
| POST | `/api/tickets/{id}/confirm` | Store confirms | Store Manager |
| POST | `/api/tickets/{id}/close` | Close ticket | System/IT Manager |
| POST | `/api/tickets/{id}/reopen` | Reopen ticket | Store Manager |
| POST | `/api/tickets/{id}/escalate` | Escalate ticket | IT Manager/System |

### 4.3 Comments & Attachments

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/tickets/{id}/comments` | Get all comments |
| POST | `/api/tickets/{id}/comments` | Add comment |
| POST | `/api/tickets/{id}/attachments` | Upload attachment |
| GET | `/api/tickets/{id}/activity` | Get activity log |

### 4.4 Dashboards & Reports

| Method | Endpoint | Description | Roles |
|--------|----------|-------------|-------|
| GET | `/api/tickets/dashboard/store/{store_id}` | Store dashboard | Store Manager |
| GET | `/api/tickets/dashboard/it` | IT dashboard | IT Team |
| GET | `/api/tickets/dashboard/admin` | Admin dashboard | Admin |
| GET | `/api/tickets/reports/summary` | Summary report | Manager+ |
| GET | `/api/tickets/reports/sla` | SLA report | IT Manager+ |

### 4.5 Master Data

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/ticket-types` | Get all ticket types |
| GET | `/api/ticket-types/{category}` | Get types by category |
| GET | `/api/ticket-categories` | Get all categories |
| GET | `/api/it-engineers` | Get IT engineers |
| GET | `/api/it-engineers/available` | Get available engineers |

---

## 5. Frontend Components

### 5.1 Pages Structure

```
/app/modules/
  └── tickets-hub.tsx              # Main ticket hub with sub-tabs

/app/tickets/
  ├── create.tsx                   # Create new ticket
  ├── [ticket_id].tsx              # Ticket detail page
  ├── my-tickets.tsx               # Store Manager's tickets
  ├── pending-approval.tsx         # Store Director approval queue
  ├── it-queue.tsx                 # IT Engineer work queue
  └── assignments.tsx              # IT Manager assignment view

/app/tickets/dashboards/
  ├── store-dashboard.tsx          # Store level dashboard
  ├── it-dashboard.tsx             # IT team dashboard
  └── admin-dashboard.tsx          # Admin reports dashboard
```

### 5.2 Component Hierarchy

```
TicketsHub
├── Sub-tabs
│   ├── My Tickets (Store Manager)
│   ├── Pending Approval (Store Director)
│   ├── IT Queue (IT Engineer)
│   ├── All Tickets (IT Manager/Admin)
│   └── Dashboard (Reports)
│
├── TicketList
│   ├── TicketCard
│   │   ├── PriorityBadge
│   │   ├── StatusBadge
│   │   └── AssigneeAvatar
│   └── FilterBar
│       ├── CategoryFilter
│       ├── PriorityFilter
│       ├── StatusFilter
│       └── DateRangeFilter
│
├── TicketDetail
│   ├── TicketHeader
│   ├── TicketInfo
│   ├── TicketTimeline
│   ├── CommentSection
│   ├── AttachmentGallery
│   └── ActionButtons
│
├── CreateTicket
│   ├── CategorySelector
│   ├── TypeSelector
│   ├── DescriptionForm
│   ├── AttachmentUploader
│   └── DeviceSelector
│
└── Dashboards
    ├── StatCards
    ├── TicketsByCategory (PieChart)
    ├── TicketsTrend (LineChart)
    ├── SLACompliance (GaugeChart)
    └── TopIssues (BarChart)
```

---

## 6. UI/UX Design

### 6.1 Color Scheme (Priority Based)

```css
--priority-critical: #EF4444;  /* Red */
--priority-high: #F97316;      /* Orange */
--priority-medium: #EAB308;    /* Yellow */
--priority-low: #3B82F6;       /* Blue */

--status-open: #6B7280;        /* Gray */
--status-pending: #F59E0B;     /* Amber */
--status-approved: #10B981;    /* Green */
--status-assigned: #3B82F6;    /* Blue */
--status-in-progress: #8B5CF6; /* Purple */
--status-resolved: #22C55E;    /* Green */
--status-closed: #6B7280;      /* Gray */
--status-escalated: #EF4444;   /* Red */
```

### 6.2 Ticket Card Layout

```
┌────────────────────────────────────────────────────┐
│ [CRITICAL]  TKT-2026-00001          ⏱️ 1h 30m ago │
├────────────────────────────────────────────────────┤
│ POS not starting at counter 2                      │
│                                                    │
│ 📍 Dubai Mall Store  •  🖥️ POS Counter 2          │
│                                                    │
│ ┌──────────┐  Status: IN PROGRESS                  │
│ │  👤 RK   │  Assigned: Ravi Kumar                 │
│ └──────────┘  SLA: 30 mins remaining               │
│                                                    │
│ [💬 3 comments]  [📎 2 attachments]                │
└────────────────────────────────────────────────────┘
```

---

## 7. Notification Triggers

| Event | Recipients | Channel |
|-------|------------|---------|
| Ticket Created | Store Director, IT Manager | In-app, Email |
| Ticket Approved | IT Manager, Creator | In-app |
| Ticket Assigned | IT Engineer, Creator | In-app, Email |
| Status Updated | Creator, Assignee | In-app |
| Comment Added | All stakeholders | In-app |
| SLA Warning (50% time) | Assignee, IT Manager | In-app |
| SLA Breached | IT Manager, Admin | In-app, Email |
| Ticket Resolved | Creator, Store Director | In-app |
| Ticket Escalated | Next Level, IT Manager | In-app, Email |

---

## 8. Implementation Roadmap (Phase 1)

### Week 1: Foundation
- [ ] Database schema setup (MongoDB collections)
- [ ] Ticket types & categories master data
- [ ] Basic CRUD APIs for tickets
- [ ] Ticket creation form (frontend)

### Week 2: Workflow
- [ ] Status workflow implementation
- [ ] Approval flow (Store Director)
- [ ] Assignment flow (IT Manager)
- [ ] Comments & activity log

### Week 3: Dashboards
- [ ] Store Manager dashboard
- [ ] IT Engineer work queue
- [ ] IT Manager assignment view
- [ ] Basic stats & counters

### Week 4: Polish
- [ ] Attachments upload
- [ ] Notifications (in-app)
- [ ] Filter & search
- [ ] Mobile responsiveness
- [ ] Testing & bug fixes

---

## 9. Future Phases

### Phase 2: SLA & Escalation
- Automatic SLA tracking
- Escalation engine
- Email notifications
- WhatsApp integration

### Phase 3: Device Monitoring
- Device registry
- Auto-ticket creation
- Device health dashboard
- Maintenance scheduling

### Phase 4: AI & Analytics
- AI ticket classification
- Similar issue detection
- Predictive maintenance
- Advanced analytics

---

## 10. Security Considerations

- Role-based access control (RBAC)
- Audit trail for all actions
- Secure file upload with virus scanning
- Rate limiting on API endpoints
- Data encryption at rest and in transit

---

*Document created for Nishka One Platform - Support Tickets Module*
