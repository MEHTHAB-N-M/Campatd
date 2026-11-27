# CampyTeq — Project Viva Examination Guide

## 15 Critical Technical Questions & Answers for Viva Examiners

This guide contains the exact conceptual, architectural, and mathematical explanations required to defend **CampyTeq: Period Attendance & 75% Risk Radar on a Secure Multi-Tenant Foundation** during a project examination or viva voce.

---

### Q1: Why did you choose row-level multi-tenancy instead of schema-per-tenant or database-per-tenant?
**Answer:**
Row-level multi-tenancy (`TenantModel` with a `college` Foreign Key) was chosen because:
1. **Resource Efficiency**: A single database connection pool and shared migration pipeline supports hundreds of college tenants without the RAM, file descriptor, and migration overhead of maintaining separate schemas or database instances.
2. **Global Governance & Cross-College Auditing**: It allows the platform operator (`SUPER_ADMIN`) to run cross-tenant health checks and security audit log aggregations with standard relational joins rather than distributed queries.
3. **Simplicity and Maintainability**: SQLite works seamlessly in local development and testing, while PostgreSQL scales identically in production using PostgreSQL row-level security or Django middleware filtering.

---

### Q2: How does CampyTeq guarantee that College A can never read or tamper with College B's data?
**Answer:**
Data isolation is enforced at three distinct layers:
1. **Model Layer (`TenantModel`)**: Every business model inherits from `TenantModel`, enforcing `college = ForeignKey("colleges.College")`.
2. **QuerySet Layer (`TenantManager`)**: Database queries automatically filter on `request.user.college`.
3. **Controller / Scoping Layer**: All API views verify that foreign keys (such as `student_id`, `class_section_id`, or `subject_id`) match `request.user.college`. Any request attempting to reference an entity belonging to another college returns **HTTP 404 Not Found**, completely preventing cross-tenant existence enumeration.

---

### Q3: What is "Active-Role RBAC", and why is it superior to taking the union of a user's permissions?
**Answer:**
In higher-education institutions, senior faculty members frequently hold multiple roles (for example, a Professor who is an HOD and also acts as a teaching Faculty member).
- **The Flaw of Role Union**: In standard RBAC, permissions accumulate. If an HOD switches context to teach a period, their account still holds HOD administrative privileges, creating security and audit confusion.
- **CampyTeq's Active-Role Rule**: Permissions are evaluated strictly against the user's currently active role (`request.user.active_role`). When acting as `FACULTY`, the user cannot access HOD departmental approval screens or college-wide configurations. Every action is signed by the exact role assumed at that moment.

---

### Q4: If JWTs are stateless, how does CampyTeq achieve "Instant Revocation" when a role or assignment is deactivated?
**Answer:**
Standard JWTs are vulnerable to a time window where a deactivated user retains access until token expiration.
CampyTeq solves this by verifying the live database state on **every single request**:
In `common/permissions.py`, `HasGranularPermission` queries `UserRole.objects.filter(user=request.user, role=active_role, is_active=True).exists()`.
If an administrator deactivates the user's role or a `SubjectAssignment` expires, the very next HTTP request evaluates to `False` and returns **HTTP 403 Forbidden**, with zero token caching across requests.

---

### Q5: What happens when a user switches roles via `POST /api/v1/accounts/switch-role/`?
**Answer:**
1. **Verification**: The backend queries `UserRole` to verify that the authenticated user holds an active assignment for the target role.
2. **Audit Logging**: An immutable audit entry is created in `AuditLog` recording the user, old role, new role, IP address, and timestamp.
3. **Token Refresh**: A new JWT access token is minted containing the updated `active_role` claim.
4. **Immediate Client Navigation**: The frontend receives the new token and re-renders navigation modules dynamically based on the permissions of the newly assumed role.

---

### Q6: What is the exact formula for the 75% Risk Radar, and how are theory vs. lab hours combined?
**Answer:**
Running percentage ($P$) is defined as:
$$P = \left( \frac{\text{attended\_hours}}{\text{conducted\_hours}} \right) \times 100$$
- Theory lectures (`REGULAR`, `EXTRA`, `TUTORIAL`) count as **1.0 hour**.
- Practical laboratory sessions (`LAB`) count as **2.0 hours**.
Total conducted hours is the sum of conducted session weights; total attended hours is the sum of weights where `status == 'PRESENT'`.
If no classes have been conducted yet ($\text{conducted\_hours} = 0$), the formula returns $100.0\%$, avoiding zero-division crashes.

---

### Q7: If a student has attendance of exactly 75.0%, are they flagged as at-risk?
**Answer:**
**No.** The statutory threshold rule is strictly:
$$\text{At Risk} \iff P < 75.0\%$$
- $75.0\% < 75.0\%$ evaluates to `False`. A student with exactly 75.0% is **safe and eligible for examinations**.
- Only a student strictly below 75.0% (e.g. $74.99\%$) is flagged on the Risk Radar.

---

### Q8: How is the "Classes Needed to Recover" formula derived mathematically?
**Answer:**
To regain eligibility, a student must reach at least $T = 75\%$ by attending $x$ consecutive upcoming 1-hour sessions:
$$\frac{a + x}{c + x} \ge \frac{T}{100}$$
Cross-multiplying:
$$100(a + x) \ge T(c + x)$$
$$(100 - T)x \ge Tc - 100a$$
$$x \ge \frac{Tc - 100a}{100 - T}$$
Substituting $T = 75$:
$$x \ge \frac{75c - 100a}{25} = 3c - 4a$$
Therefore:
$$\text{classes\_needed} = \max(0, \lceil 3c - 4a \rceil)$$
*Example*: If $c = 20$ and $a = 14$ ($P = 70.0\%$), $x = 3(20) - 4(14) = 60 - 56 = 4$ classes. Attending 4 consecutive classes yields $(14 + 4)/(20 + 4) = 18/24 = 75.0\%$.

---

### Q9: Why does an unlinked or unverified ward ID return HTTP 404 instead of HTTP 403 to a Parent?
**Answer:**
This is **Parent Enumeration Safety**:
If the server returned `403 Forbidden` for existing students not linked to the parent, and `404 Not Found` for nonexistent student IDs, an attacker could iterate through roll numbers or UUIDs to confirm which student IDs exist in the institution.
By returning **HTTP 404 Not Found** for any ID not actively linked and verified in `ParentWardLink`, the system prevents information leakage and ID enumeration attacks.

---

### Q10: Why is the `SUPER_ADMIN` locked out of student attendance data?
**Answer:**
This enforces the **Principle of Least Privilege**:
A SaaS platform operator manages college onboarding, tenant domains, database backups, and global audit logs. They have zero academic or pedagogical need to inspect student attendance, names, or performance records. Locking `SUPER_ADMIN` out of student attendance querysets protects institutional privacy and statutory data compliance.

---

### Q11: How does the system prevent duplicate attendance marking for the same period?
**Answer:**
Uniqueness is enforced at both the database and business layers:
1. `AttendanceSession` has a unique database constraint:
   `UniqueConstraint(fields=['timetable_entry', 'date'], condition=Q(timetable_entry__isnull=False, is_deleted=False))`
2. `StudentAttendance` enforces uniqueness on the `(session, student)` pair.
3. Marking requests for future dates (`date > today`) or for days not matching the timetable entry's `day_of_week` are rejected with HTTP 400 validation errors.

---

### Q12: How are attendance corrections handled, and how does the system prevent unauthorized modifications?
**Answer:**
1. **Same-Faculty Restriction**: A correction can only be submitted by the faculty member who conducted the period (or the Principal). An attempt by another faculty member raises `PermissionDenied` (403).
2. **Immutable Audit Trail**: Whenever attendance status changes (e.g. from `ABSENT` to `PRESENT`), the system writes an `ATTENDANCE_CORRECTION` record to `AuditLog` capturing:
   - User and acting role
   - Student ID and roll number
   - Session ID and date
   - Old status vs. new status
   - Reason / remarks

---

### Q13: Why is the `AuditLog` table immutable, and how is immutability enforced in Django?
**Answer:**
Audit logs must be tamper-evident for administrative accountability:
1. **Model `save()` Override**: The `save()` method in `AuditLog` raises a `ValidationError` if `self.pk` already exists, disallowing `UPDATE` statements.
2. **Model `delete()` Override**: The `delete()` method raises a `ValidationError`, disallowing row deletions.
3. **Manager Overrides**: Bulk `.update()` and `.delete()` calls on `AuditLog.objects` raise `PermissionDenied`.
4. **Django Admin Protections**: Admin permissions (`has_add_permission`, `has_change_permission`, `has_delete_permission`) are set to `False`.

---

### Q14: How are in-app attendance alerts triggered and scoped to the right roles?
**Answer:**
1. **Trigger Condition**: When attendance is calculated and overall percentage drops below 75%, `AttendanceAlert.objects.update_or_create` records an in-app alert with percentage and recovery classes needed.
2. **Role-Based Scoping (`AttendanceAlertViewSet`)**:
   - `STUDENT`: Sees own alerts only.
   - `PARENT`: Sees alerts for verified linked wards only.
   - `FACULTY`: Sees alerts for students in classes assigned to them via `SubjectAssignment`.
   - `HOD`: Sees alerts for students within their department.
   - `PRINCIPAL`: Sees college-wide alerts.
   - `SUPER_ADMIN`: Access refused.

---

### Q15: How do `seed_demo` and `reset_demo` ensure idempotence and prevent security leaks in production?
**Answer:**
1. **Idempotence**: `seed_demo` uses `update_or_create` with natural business keys (`code`, `email`, `student_number`), ensuring that running the command multiple times never creates duplicate rows or corrupts references.
2. **Clean Reset**: `reset_demo` purges all seeded records using reverse dependency deletion while leaving core schema intact.
3. **Production Safety Gate**: Both commands verify:
   ```python
   if not settings.DEBUG and not getattr(settings, 'DEMO_MODE', False):
       raise CommandError("Cannot run in production mode.")
   ```
   This prevents demo accounts with default passwords (`Password123!`) from ever existing in a production environment.
