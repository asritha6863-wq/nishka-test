# Test Credentials - Nishka One

## Admin Portal (at /api/portal)
- **SuperAdmin**: `superadmin` / `1`
- **HR**: `007` / `1`
- **Manager**: `018` / `1`
- **Portal Admin (HR role)**: `110` / `1`

## Mobile App (Expo Web)
- Same credentials as above (same auth system)
- **Employee**: `043` / `1`
- **Employee**: `157` / `1`

## BioTime Integration
- **URL**: `http://nishkahq.dyndns.org:8081`
- **Username**: `admin`
- **Password**: `$$nishdxb2025#`

## Branch GPS (Geofence 50m radius)
- **KARAMA**: lat `25.2485`, lng `55.3095`
- **BARSHA**: lat `25.1018`, lng `55.2015`

## Notes
- User 110 (JIJI SAJITHA) was changed from `employee` to `hr` role during bug fix
- Mobile check-in is DISABLED by default for all employees (BioTime machine only)
- To enable mobile check-in: POST `/api/biotime/mobile-checkin-toggle` with `{employee_id, allow_mobile: true}`
