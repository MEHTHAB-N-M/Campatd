# CampyTeq — Architecture & Security Specification

## Period Attendance & 75% Risk Radar on a Multi-Tenant Foundation

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart TD
    subgraph Client["Client Tier (React 18 + Vite + TypeScript)"]
        UI["Role-Adaptive UI\n(Dynamic Nav from Backend)"]
    end

    subgraph Gateway["Security Gateway & Middleware"]
        AuthMiddleware["JWT Authentication\n(SimpleJWT)"]
        TenantMiddleware["Tenant Scoping Middleware\n(request.user.college)"]
        ActiveRoleEnforcer["Active-Role RBAC Validator\n(Live DB check against UserRole)"]
    end

    subgraph Service["Application & Domain Services"]
        AttendanceMarking["Period Attendance Engine\n(Unique student, period, date)"]
        RiskEngine["75% Risk Radar Engine\n(Hours weighting & recovery formula)"]
        ScopingService["Unified Scoping Service\n(academics/scoping.py)"]
    end

    subgraph Storage["Persistence & Audit (PostgreSQL / SQLite)"]
        TenantTables[("Tenant Scoped Models\n(TenantModel FK -> College)")]
        ImmutableAudit[("Immutable AuditLog\n(Append-only, no update/delete)")]
    end

    UI --> AuthMiddleware
    AuthMiddleware --> TenantMiddleware
    TenantMiddleware --> ActiveRoleEnforcer
    ActiveRoleEnforcer --> ScopingService
    ScopingService --> AttendanceMarking
    ScopingService --> RiskEngine
    AttendanceMarking --> TenantTables
    AttendanceMarking -.->|"Audited Correction"| ImmutableAudit
    ActiveRoleEnforcer -.->|"Audited Role Switch"| ImmutableAudit
    RiskEngine --> TenantTables
```

---

## 2. Row-Level Multi-Tenancy

CampyTeq implements **row-level multi-tenancy** where multiple institutions share a single database while maintaining absolute cryptographic and logical isolation.

1. **`TenantModel` (`common.models.TenantModel`)**:
   - Every domain model inherits from `TenantModel`, which enforces a foreign key `college = ForeignKey("colleges.College", on_delete=CASCADE)`.
2. **Automatic Query Scoping**:
   - `TenantManager` and `TenantQuerySet` automatically filter all database operations to `college=request.user.college`.
   - Any query attempting to access or reference a resource from another college returns **HTTP 404 Not Found** or raises `PermissionDenied`, preventing resource existence enumeration.
3. **Immutability of College FK**:
   - Once a record is assigned to a college, `college_id` cannot be modified by client requests or API payloads.

---

## 3. Active-Role RBAC & Instant Revocation

CampyTeq enforces **Active-Role Only RBAC**, solving a critical design flaw common in university systems where users accumulate permissions across multiple assignments.

### Active Role Principle
- A user may hold multiple roles (e.g. an HOD who also holds a teaching assignment as `FACULTY`).
- Every held role is tracked in `UserRole(user, college, role, source, is_active)`.
- At any given moment, the user operates under strictly **one active role** (`request.user.active_role`), embedded in short-lived JWT claims.
- **No Role Accumulation**: The system evaluates permissions strictly against the active role. An HOD acting in the `FACULTY` role has zero HOD departmental approval privileges.

### Live DB Re-Validation (Instant Revocation)
- In standard JWT systems, revoking a role or permission requires waiting for token expiration.
- In CampyTeq, `common.permissions.HasGranularPermission` queries the live `UserRole` table on **every HTTP request**:
  ```python
  # common/permissions.py
  is_held = UserRole.objects.filter(
      user=user,
      role=acting_role,
      is_active=True
  ).exists()
  if not is_held:
      raise PermissionDenied("Active role is deactivated or no longer held.")
  ```
- **Instant Revocation**: When an administrator deactivates a `UserRole` or an assignment expires, the user's next HTTP request is refused immediately, with zero token caching across requests.

### Audited Role Switching
- Endpoint: `POST /api/v1/accounts/switch-role/`
- Validates that the user holds the target role in `UserRole` with `is_active=True`.
- Writes an immutable record to `AuditLog`:
  `{user, acting_role: target_role, action: "ROLE_SWITCH", old_values: {old_role}, new_values: {new_role}, ip_address}`.
- Issues refreshed tokens containing the updated `active_role` claim.

---

## 4. The 75% Risk Radar Engine & Mathematical Formulas

The Risk Radar engine resides in `backend/attendance/risk_engine.py` with canonical formulas and zero arbitrary hardcoded percentages.

### 4.1 Running Attendance Percentage ($P$)
$$P = \left( \frac{\text{attended\_hours}}{\text{conducted\_hours}} \right) \times 100$$

- **Lecture Hours vs. Lab Hours**:
  - Theory lectures (`REGULAR`, `EXTRA`, `TUTORIAL`): weighted at **1.0 hour**.
  - Practical lab sessions (`LAB`): weighted at **2.0 hours**.
  - $\text{conducted\_hours} = \sum (\text{session weights})$
  - $\text{attended\_hours} = \sum (\text{session weights where status} = \text{'PRESENT'})$

### 4.2 Strict 75% Threshold Rule
$$\text{At Risk} \iff P < 75.0\%$$
- **Edge Case: Exactly 75.0%**: $75.0\% < 75.0\%$ is `False`. A student with exactly 75.0% is **not** at risk.
- **Edge Case: 74.99%**: $74.99\% < 75.0\%$ is `True`. Flagged immediately.
- **Edge Case: Conducted Hours = 0**: If no sessions have been conducted yet ($\text{conducted\_hours} = 0$), the formula safely returns $100.0\%$, $\text{is\_at\_risk} = \text{False}$, and $0$ recovery classes, avoiding zero-division crashes.

### 4.3 Mathematical Derivation of "Classes Needed to Recover"
Let:
- $c = \text{conducted\_hours}$
- $a = \text{attended\_hours}$
- $T = \text{target percentage threshold} = 75$
- $x = \text{consecutive upcoming 1-hour classes the student must attend}$

To regain examination eligibility, the student must achieve:
$$\frac{a + x}{c + x} \ge \frac{T}{100}$$

Multiplying both sides by $100(c + x)$:
$$100(a + x) \ge T(c + x)$$
$$100a + 100x \ge Tc + Tx$$
$$(100 - T)x \ge Tc - 100a$$
$$x \ge \frac{Tc - 100a}{100 - T}$$

For $T = 75$:
$$x \ge \frac{75c - 100a}{25} = 3c - 4a$$

Therefore:
$$\text{classes\_needed\_to\_recover} = \max\left(0, \left\lceil \frac{Tc - 100a}{100 - T} \right\rceil\right)$$

**Numerical Proof**:
Suppose 20 hours have been conducted ($c=20$) and a student attended 14 hours ($a=14$):
- Current percentage: $14 / 20 \times 100 = 70.0\%$ (At Risk).
- Classes needed: $3(20) - 4(14) = 60 - 56 = 4$ classes.
- Verification: If the student attends the next 4 consecutive classes:
  $$\text{New Percentage} = \frac{14 + 4}{20 + 4} = \frac{18}{24} = 75.0\% \quad (\text{Eligibility Recovered!})$$

---

## 5. Threat Model & Security Controls (5 Specific Attacks)

| # | Threat Vector | Malicious Intent | CampyTeq Countermeasure |
|---|---|---|---|
| **1** | **Parent Ward ID Enumeration** | Attacker queries `/api/v1/parent/wards/{id}/` with sequential UUIDs or roll numbers to map valid student IDs. | **404 Safety**: `resolve_verified_ward` checks `parent=request.user, student_id=id, is_verified=True`. If unlinked or unverified, returns **HTTP 404 Not Found** (never 403 or 200), revealing zero existence information. |
| **2** | **Cross-College Tenant Tampering** | Attacker injects another college's ID in request headers or URL query parameters (`?college=...`). | **Query Scoping**: Middleware forces `college=request.user.college`. All querysets filter against the authenticated user's tenant. Foreign college resources return 404. |
| **3** | **Unauthorized Attendance Marking** | A faculty member attempts to mark attendance for a class or subject assigned to another instructor. | **Assignment Authorization**: `AttendanceSessionViewSet` and `mark_bulk` verify active `SubjectAssignment(faculty=user.faculty_profile, subject=session.subject, class_section=session.class_section, is_active=True)`. Unassigned attempts raise `PermissionDenied` (403). |
| **4** | **JWT Role Claim Tampering** | Attacker captures a student token and tampers with the `active_role` claim to claim `PRINCIPAL`. | **Live DB Re-Validation**: On every request, `HasGranularPermission` queries `UserRole.objects.filter(user=user, role=active_role, is_active=True)`. Tampered claims fail immediately. |
| **5** | **Super Admin Student Data Snooping** | A platform administrator inspects student grades, attendance, or personal records. | **Super Admin Lockout**: `SUPER_ADMIN` active role is explicitly blocked from student attendance querysets (`return StudentAttendance.objects.none()`). Super Admin only accesses college provisioning and global audit logs. |

---

## 6. Immutable Audit Log Specification

The `AuditLog` table (`accounts.models.AuditLog`) tracks critical security and academic events.

- **Immutability Guarantee**:
  - `save()` overrides disallow modifying existing records (`cannot update existing AuditLog`).
  - `delete()` overrides disallow deleting records (`AuditLog records are immutable`).
  - Django Admin disables `has_add_permission`, `has_change_permission`, and `has_delete_permission`.
- **Recorded Events**:
  - `ROLE_SWITCH`: Records old role, new role, IP address, user agent, acting role.
  - `ATTENDANCE_CORRECTION`: Records old status, new status, session date, faculty user, old and new remarks.
  - `SUBJECT_ASSIGNMENT_CHANGE`: Records faculty, subject, class section, and activation status.
