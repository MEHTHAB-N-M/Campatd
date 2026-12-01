"use client";

import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  Users,
  GraduationCap,
  CalendarCheck,
  ShieldCheck,
  Building,
  Building2,
  ExternalLink,
  Layers,
  CheckCircle,
  AlertTriangle,
  Plus,
  ArrowRight,
  TrendingUp,
  BarChart3,
  Trash2,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/lib/auth";
import { apiRequest, DJANGO_ADMIN_URL } from "@/lib/api";

interface CollegeItem {
  id: string;
  name: string;
  code: string;
  domain?: string;
  status: string;
  principal_name?: string;
  principal_email?: string;
  total_students?: number;
  total_faculty?: number;
  total_departments?: number;
}

interface DepartmentSummary {
  department_id: string;
  department_name: string;
  department_code: string;
  total_students: number;
  at_risk_count: number;
  average_attendance_percentage: number;
}

interface CampusSummaryData {
  college_name: string;
  college_code: string;
  total_students: number;
  overall_attendance_percentage: number;
  total_at_risk_count: number;
  departments: DepartmentSummary[];
}

interface DefaulterStudent {
  student_id: string;
  student_name: string;
  roll_number: string;
  department_name: string;
  attendance_percentage: number;
  conducted_sessions: number;
  attended_sessions: number;
  missed_sessions: number;
  classes_needed_to_recover: number;
}

export function AdminDashboard() {
  const { user } = useAuth();
  const activeRole = user?.active_role || user?.role || "";

  const isSuperAdmin = activeRole === "SUPER_ADMIN";
  const isPrincipal = activeRole === "PRINCIPAL";
  const isHOD = activeRole === "HOD";

  // Super Admin state
  const [colleges, setColleges] = useState<CollegeItem[]>([]);
  const [isCollegeModalOpen, setIsCollegeModalOpen] = useState(false);
  const [collegeName, setCollegeName] = useState("");
  const [collegeCode, setCollegeCode] = useState("");
  const [collegeSlug, setCollegeSlug] = useState("");
  const [collegeDomain, setCollegeDomain] = useState("");
  const [principalName, setPrincipalName] = useState("");
  const [principalEmail, setPrincipalEmail] = useState("");
  const [principalPassword, setPrincipalPassword] = useState("Password123!");
  const [collegeError, setCollegeError] = useState("");
  const [collegeSuccess, setCollegeSuccess] = useState("");
  const [creatingCollege, setCreatingCollege] = useState(false);

  // Delete college state
  const [deletingCollege, setDeletingCollege] = useState<CollegeItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  // Principal state
  const [campusSummary, setCampusSummary] = useState<CampusSummaryData | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);

  // HOD state
  const [departmentDefaulters, setDepartmentDefaulters] = useState<DefaulterStudent[]>([]);
  const [hodLoading, setHodLoading] = useState(false);

  useEffect(() => {
    if (isSuperAdmin) {
      loadColleges();
    } else if (isPrincipal) {
      loadCampusSummary();
    } else if (isHOD) {
      loadDepartmentRiskRadar();
    }
  }, [activeRole, user]);

  const loadColleges = async () => {
    try {
      const res = await apiRequest<{ results: CollegeItem[] } | CollegeItem[]>("/colleges/");
      const list = Array.isArray(res) ? res : res.results || [];
      setColleges(list);
    } catch (err) {
      console.error("Failed to load colleges:", err);
    }
  };

  const handleDeleteCollege = async () => {
    if (!deletingCollege) return;
    setIsDeleting(true);
    setDeleteError("");
    try {
      await apiRequest(`/colleges/${deletingCollege.id}/`, {
        method: "DELETE",
      });
      // Clear active college if the deleted one was selected
      if (typeof window !== "undefined") {
        const activeId = localStorage.getItem("campyteq_active_college_id") || localStorage.getItem("campus360_active_college_id");
        if (activeId === deletingCollege.id) {
          localStorage.removeItem("campyteq_active_college_id");
          localStorage.removeItem("campus360_active_college_id");
        }
      }
      setDeletingCollege(null);
      await loadColleges();
    } catch (err: any) {
      console.error("Failed to delete college:", err);
      setDeleteError(err.message || "Failed to delete college. Please try again.");
    } finally {
      setIsDeleting(false);
    }
  };

  const loadCampusSummary = async () => {
    setSummaryLoading(true);
    try {
      const data = await apiRequest<CampusSummaryData>("/attendance/records/campus-summary/");
      setCampusSummary(data);
    } catch (err) {
      console.error("Failed to load campus summary:", err);
    } finally {
      setSummaryLoading(false);
    }
  };

  const loadDepartmentRiskRadar = async () => {
    setHodLoading(true);
    try {
      const data = await apiRequest<DefaulterStudent[]>("/attendance/records/defaulters/");
      setDepartmentDefaulters(Array.isArray(data) ? data : (data as any)?.results || []);
    } catch (err) {
      console.error("Failed to load department risk radar:", err);
    } finally {
      setHodLoading(false);
    }
  };

  const handleCreateCollegeAndPrincipal = async (e: React.FormEvent) => {
    e.preventDefault();
    setCollegeError("");
    setCollegeSuccess("");
    setCreatingCollege(true);
    try {
      const collegePayload = {
        name: collegeName,
        code: collegeCode.toUpperCase(),
        slug: collegeSlug.toLowerCase() || collegeCode.toLowerCase(),
        domain: collegeDomain || `${collegeCode.toLowerCase()}.edu`,
        status: "ACTIVE",
      };
      const createdCollege = await apiRequest<{ id: string; name: string; code: string }>("/colleges/", {
        method: "POST",
        body: JSON.stringify(collegePayload),
      });

      const parts = principalName.trim().split(" ");
      const firstName = parts[0] || "Dr.";
      const lastName = parts.slice(1).join(" ") || "Principal";

      await apiRequest("/users/", {
        method: "POST",
        body: JSON.stringify({
          email: principalEmail,
          password: principalPassword,
          first_name: firstName,
          last_name: lastName,
          role: "PRINCIPAL",
          college: createdCollege.id,
          status: "ACTIVE",
        }),
      });

      setCollegeSuccess(`Successfully created ${createdCollege.name} and provisioned Principal (${principalEmail})!`);
      loadColleges();
      setCollegeName("");
      setCollegeCode("");
      setCollegeSlug("");
      setCollegeDomain("");
      setPrincipalName("");
      setPrincipalEmail("");
    } catch (err: any) {
      setCollegeError(err.message || "Failed to create college and principal.");
    } finally {
      setCreatingCollege(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* =========================================================================
          BANNER
         ========================================================================= */}
      <div className="p-6 rounded-2xl bg-gradient-to-r from-indigo-950/70 via-slate-900/60 to-purple-950/60 border border-indigo-500/30 backdrop-blur-xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="text-xs border-indigo-500/40 text-indigo-300">
                {isSuperAdmin
                  ? "👑 Super Admin Executive Command"
                  : isPrincipal
                  ? `🏛️ Principal Console • ${user?.college?.name || "Campus Administration"}`
                  : `🎓 HOD Command • Department Level`}
              </Badge>
              <span className="text-xs text-muted-foreground">Period Attendance & 75% Risk Radar</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-white mt-1">
              Welcome, {user?.first_name} {user?.last_name}!
            </h1>
            <p className="text-sm text-slate-300 mt-0.5">
              {isSuperAdmin
                ? "Global Multi-Tenant Administration. Create colleges, provision Principals, and inspect global immutable audit logs."
                : isPrincipal
                ? "Institutional Attendance Overview. Monitor college-wide attendance rates, department defaulters, and college audit logs."
                : "Departmental Attendance & Subject Operations. Assign subjects to faculty and monitor student 75% attendance risk radar."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isSuperAdmin && (
              <>
                <Button
                  size="sm"
                  onClick={() => {
                    setCollegeError("");
                    setCollegeSuccess("");
                    setIsCollegeModalOpen(true);
                  }}
                  className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow-md"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>+ Add College & Principal</span>
                </Button>
                <a
                  href={DJANGO_ADMIN_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow-md transition-all"
                  title="Direct Access to Django Administration"
                >
                  <span>Django Admin</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </>
            )}

            {isPrincipal && (
              <Link to="/dashboard/audit">
                <Button size="sm" variant="outline" className="text-xs border-indigo-500/40 text-indigo-300">
                  <ShieldCheck className="h-4 w-4 mr-1.5 text-indigo-400" /> College Audit Log
                </Button>
              </Link>
            )}

            {isHOD && (
              <>
                <Link to="/dashboard/timetable">
                  <Button size="sm" variant="gradient" className="text-xs">
                    <CalendarCheck className="h-4 w-4 mr-1.5" /> Subject Assignments
                  </Button>
                </Link>
                <Link to="/dashboard/students">
                  <Button size="sm" variant="outline" className="text-xs border-indigo-500/40 text-indigo-300">
                    <GraduationCap className="h-4 w-4 mr-1.5" /> Department Roster
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </div>

      {/* =========================================================================
          ROLE-SPECIFIC CONTENT
         ========================================================================= */}

      {/* 1. SUPER ADMIN VIEW */}
      {isSuperAdmin && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Registered Colleges
                </CardTitle>
                <Building2 className="h-4 w-4 text-indigo-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{colleges.length}</div>
                <p className="text-xs text-muted-foreground mt-1">Multi-tenant isolated entities</p>
              </CardContent>
            </Card>

            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Data Scope
                </CardTitle>
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-emerald-400">Zero Student Data</div>
                <p className="text-xs text-muted-foreground mt-1">Super Admin restricted from student PII</p>
              </CardContent>
            </Card>

            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Global Audit Log
                </CardTitle>
                <ShieldCheck className="h-4 w-4 text-indigo-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">Immutable</div>
                <p className="text-xs text-muted-foreground mt-1">Append-only security records</p>
              </CardContent>
            </Card>

            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  System Console
                </CardTitle>
                <ExternalLink className="h-4 w-4 text-purple-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">Active</div>
                <p className="text-xs text-muted-foreground mt-1">PostgreSQL/SQLite Engine</p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base font-semibold">Colleges & Tenants</CardTitle>
                <CardDescription>All academic institutions onboarded on CampyTeq</CardDescription>
              </div>
              <Button size="sm" onClick={() => setIsCollegeModalOpen(true)}>
                <Plus className="h-4 w-4 mr-1.5" /> Add College
              </Button>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-secondary/40 text-muted-foreground border-b border-border/40">
                    <tr>
                      <th className="p-3">College Name</th>
                      <th className="p-3">Code</th>
                      <th className="p-3">Principal</th>
                      <th className="p-3 text-center">Students</th>
                      <th className="p-3 text-center">Faculty</th>
                      <th className="p-3 text-center">Depts</th>
                      <th className="p-3">Status</th>
                      <th className="p-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/20">
                    {colleges.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="p-6 text-center text-muted-foreground">
                          No colleges onboarded yet. Click &quot;Add College&quot; above to provision a college tenant.
                        </td>
                      </tr>
                    ) : (
                      colleges.map((col) => (
                        <tr key={col.id} className="hover:bg-secondary/20">
                          <td className="p-3 font-semibold text-foreground">
                            <div>{col.name}</div>
                            <div className="text-[10px] text-muted-foreground font-normal">{col.domain || "—"}</div>
                          </td>
                          <td className="p-3">
                            <Badge variant="outline">{col.code}</Badge>
                          </td>
                          <td className="p-3">
                            <div className="font-medium text-foreground">{col.principal_name || "Unassigned"}</div>
                            {col.principal_email && col.principal_email !== "—" && (
                              <div className="text-[10px] text-muted-foreground">{col.principal_email}</div>
                            )}
                          </td>
                          <td className="p-3 text-center font-bold text-foreground">{col.total_students ?? 0}</td>
                          <td className="p-3 text-center font-medium text-muted-foreground">{col.total_faculty ?? 0}</td>
                          <td className="p-3 text-center font-medium text-muted-foreground">{col.total_departments ?? 0}</td>
                          <td className="p-3">
                            <Badge variant="success">{col.status}</Badge>
                          </td>
                          <td className="p-3 text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setDeleteError("");
                                setDeletingCollege(col);
                              }}
                              className="text-red-400 hover:text-red-300 hover:bg-red-500/10 h-7 px-2.5 text-xs inline-flex items-center"
                              title={`Delete ${col.name}`}
                            >
                              <Trash2 className="h-3.5 w-3.5 mr-1" />
                              Delete
                            </Button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* 2. PRINCIPAL VIEW */}
      {isPrincipal && (
        <div className="space-y-6">
          {summaryLoading ? (
            <div className="text-center py-10 text-muted-foreground text-sm">Loading campus attendance summary...</div>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card className="glass-panel-hover">
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                      Campus Attendance
                    </CardTitle>
                    <BarChart3 className="h-4 w-4 text-indigo-400" />
                  </CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">
                      {campusSummary?.overall_attendance_percentage || 100.0}%
                    </div>
                    <div className="mt-2">
                      {(campusSummary?.overall_attendance_percentage || 100.0) >= 75.0 ? (
                        <Badge variant="success">Eligible Overall (≥ 75%)</Badge>
                      ) : (
                        <Badge variant="destructive">College Shortage Warning</Badge>
                      )}
                    </div>
                  </CardContent>
                </Card>

                <Card className="glass-panel-hover">
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                      Enrolled Students
                    </CardTitle>
                    <GraduationCap className="h-4 w-4 text-indigo-400" />
                  </CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">{campusSummary?.total_students || 0}</div>
                    <p className="text-xs text-muted-foreground mt-1">Active student body</p>
                  </CardContent>
                </Card>

                <Card className="glass-panel-hover">
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                      Students At-Risk
                    </CardTitle>
                    <AlertTriangle className="h-4 w-4 text-red-400" />
                  </CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold text-red-400">
                      {campusSummary?.total_at_risk_count || 0}
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">Below mandatory 75% threshold</p>
                  </CardContent>
                </Card>

                <Card className="glass-panel-hover">
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                      Departments
                    </CardTitle>
                    <Layers className="h-4 w-4 text-purple-400" />
                  </CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">
                      {campusSummary?.departments?.length || 0}
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">Academic faculties</p>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base font-semibold">Department Attendance & Risk Breakdown</CardTitle>
                  <CardDescription>Drill-down by academic department across the campus</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-secondary/40 text-muted-foreground border-b border-border/40">
                        <tr>
                          <th className="p-3">Department</th>
                          <th className="p-3">Code</th>
                          <th className="p-3">Total Students</th>
                          <th className="p-3">At-Risk Students (&lt; 75%)</th>
                          <th className="p-3">Average Attendance</th>
                          <th className="p-3">Health Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/20">
                        {campusSummary?.departments?.map((dept) => (
                          <tr key={dept.department_id} className="hover:bg-secondary/20">
                            <td className="p-3 font-semibold text-foreground">{dept.department_name}</td>
                            <td className="p-3">
                              <Badge variant="outline">{dept.department_code}</Badge>
                            </td>
                            <td className="p-3">{dept.total_students}</td>
                            <td className="p-3">
                              {dept.at_risk_count > 0 ? (
                                <Badge variant="destructive">{dept.at_risk_count} Defaulters</Badge>
                              ) : (
                                <Badge variant="success">0 Defaulters</Badge>
                              )}
                            </td>
                            <td className="p-3 font-semibold">
                              {dept.average_attendance_percentage}%
                            </td>
                            <td className="p-3">
                              {dept.average_attendance_percentage >= 75.0 ? (
                                <span className="text-emerald-400 font-medium flex items-center gap-1">
                                  <CheckCircle className="h-3.5 w-3.5" /> Optimal
                                </span>
                              ) : (
                                <span className="text-red-400 font-medium flex items-center gap-1">
                                  <AlertTriangle className="h-3.5 w-3.5" /> Action Required
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      )}

      {/* 3. HOD VIEW */}
      {isHOD && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Department Risk Radar
                </CardTitle>
                <AlertTriangle className="h-4 w-4 text-red-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-red-400">{departmentDefaulters.length}</div>
                <p className="text-xs text-muted-foreground mt-1">Students below 75% in department</p>
              </CardContent>
            </Card>

            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Subject Assignments
                </CardTitle>
                <CalendarCheck className="h-4 w-4 text-indigo-400" />
              </CardHeader>
              <CardContent>
                <Link to="/dashboard/timetable" className="text-xs font-semibold text-indigo-400 hover:underline flex items-center gap-1 mt-2">
                  Manage Teaching Faculty <ArrowRight className="h-3 w-3" />
                </Link>
                <p className="text-xs text-muted-foreground mt-1">Assign subjects or substitute faculty</p>
              </CardContent>
            </Card>

            <Card className="glass-panel-hover">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
                  Department Roster
                </CardTitle>
                <GraduationCap className="h-4 w-4 text-purple-400" />
              </CardHeader>
              <CardContent>
                <Link to="/dashboard/students" className="text-xs font-semibold text-purple-400 hover:underline flex items-center gap-1 mt-2">
                  View Student Records <ArrowRight className="h-3 w-3" />
                </Link>
                <p className="text-xs text-muted-foreground mt-1">Scoped strictly to own department</p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base font-semibold">Department 75% Attendance Risk Radar</CardTitle>
                <CardDescription>Defaulter students requiring recovery classes before examination eligibility</CardDescription>
              </div>
              <Link to="/dashboard/attendance">
                <Button size="sm" variant="outline" className="text-xs">
                  Full Attendance Radar
                </Button>
              </Link>
            </CardHeader>
            <CardContent>
              {hodLoading ? (
                <div className="text-center py-6 text-muted-foreground text-xs">Loading department radar...</div>
              ) : departmentDefaulters.length === 0 ? (
                <div className="text-center py-8 text-emerald-400 text-sm font-semibold flex flex-col items-center gap-2">
                  <CheckCircle className="h-8 w-8" />
                  <span>No students in your department are currently below the 75% attendance threshold!</span>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-secondary/40 text-muted-foreground border-b border-border/40">
                      <tr>
                        <th className="p-3">Student Name</th>
                        <th className="p-3">Roll Number</th>
                        <th className="p-3">Conducted</th>
                        <th className="p-3">Attended</th>
                        <th className="p-3">Current %</th>
                        <th className="p-3">Classes to Recover</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/20">
                      {departmentDefaulters.map((d) => (
                        <tr key={d.student_id} className="hover:bg-secondary/20">
                          <td className="p-3 font-semibold text-foreground">{d.student_name}</td>
                          <td className="p-3 font-mono">{d.roll_number}</td>
                          <td className="p-3">{d.conducted_sessions}</td>
                          <td className="p-3">{d.attended_sessions}</td>
                          <td className="p-3">
                            <Badge variant="destructive">{d.attendance_percentage}%</Badge>
                          </td>
                          <td className="p-3 font-semibold text-amber-400">
                            Must attend {d.classes_needed_to_recover} consecutive classes
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* =========================================================================
          ADD COLLEGE MODAL (SUPER ADMIN)
         ========================================================================= */}
      {isCollegeModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="bg-card border border-border rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-base font-bold text-foreground">Create New College & Principal</h3>
            <p className="text-xs text-muted-foreground">
              Establishes a new tenant database boundary and provisions its initial Principal administrator.
            </p>
            {collegeError && <div className="p-3 rounded-lg bg-red-500/10 text-red-400 text-xs">{collegeError}</div>}
            {collegeSuccess && <div className="p-3 rounded-lg bg-emerald-500/10 text-emerald-400 text-xs">{collegeSuccess}</div>}
            <form onSubmit={handleCreateCollegeAndPrincipal} className="space-y-3">
              <div>
                <label className="text-xs font-medium text-foreground">College Name</label>
                <Input
                  required
                  placeholder="e.g. Royal College of Technology"
                  value={collegeName}
                  onChange={(e) => setCollegeName(e.target.value)}
                  className="mt-1 text-xs"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-xs font-medium text-foreground">Code</label>
                  <Input
                    required
                    placeholder="e.g. RCT"
                    value={collegeCode}
                    onChange={(e) => setCollegeCode(e.target.value)}
                    className="mt-1 text-xs"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-foreground">Domain</label>
                  <Input
                    placeholder="e.g. rct.edu"
                    value={collegeDomain}
                    onChange={(e) => setCollegeDomain(e.target.value)}
                    className="mt-1 text-xs"
                  />
                </div>
              </div>
              <div className="pt-2 border-t border-border/40">
                <label className="text-xs font-medium text-foreground">Principal Name</label>
                <Input
                  required
                  placeholder="e.g. Dr. Ramesh Kumar"
                  value={principalName}
                  onChange={(e) => setPrincipalName(e.target.value)}
                  className="mt-1 text-xs"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-foreground">Principal Email</label>
                <Input
                  required
                  type="email"
                  placeholder="e.g. principal@rct.edu"
                  value={principalEmail}
                  onChange={(e) => setPrincipalEmail(e.target.value)}
                  className="mt-1 text-xs"
                />
              </div>
              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setIsCollegeModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" size="sm" disabled={creatingCollege}>
                  {creatingCollege ? "Creating..." : "Provision College"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =========================================================================
          DELETE COLLEGE CONFIRMATION MODAL (SUPER ADMIN)
         ========================================================================= */}
      {deletingCollege && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="bg-card border border-border rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center gap-3 text-red-400">
              <div className="p-2.5 rounded-full bg-red-500/10">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-foreground">Confirm College Deletion</h3>
                <p className="text-xs text-muted-foreground">This action will soft-delete the tenant.</p>
              </div>
            </div>

            <div className="p-3.5 rounded-lg bg-secondary/40 border border-border/40 space-y-1.5 text-xs">
              <div className="font-semibold text-foreground text-sm">{deletingCollege.name}</div>
              <div className="text-muted-foreground flex items-center gap-2">
                <span>Code: <Badge variant="outline">{deletingCollege.code}</Badge></span>
                {deletingCollege.domain && <span>Domain: {deletingCollege.domain}</span>}
              </div>
              <div className="text-muted-foreground pt-1">
                Contains <strong className="text-foreground">{deletingCollege.total_students ?? 0}</strong> students,{" "}
                <strong className="text-foreground">{deletingCollege.total_faculty ?? 0}</strong> faculty across{" "}
                <strong className="text-foreground">{deletingCollege.total_departments ?? 0}</strong> departments.
              </div>
            </div>

            {deleteError && (
              <div className="p-3 rounded-lg bg-red-500/10 text-red-400 text-xs">
                {deleteError}
              </div>
            )}

            <p className="text-xs text-muted-foreground leading-relaxed">
              Deactivating this college will exclude it from active tenant routing and immediately revoke access for all associated users. An immutable audit record (<code className="text-foreground font-mono">COLLEGE_DELETED</code>) will be recorded.
            </p>

            <div className="flex items-center justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setDeletingCollege(null);
                  setDeleteError("");
                }}
                disabled={isDeleting}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="destructive"
                size="sm"
                onClick={handleDeleteCollege}
                disabled={isDeleting}
                className="bg-red-600 hover:bg-red-700 text-white"
              >
                {isDeleting ? "Deleting..." : "Delete College"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
