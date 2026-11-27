"use client";

import React, { useState, useEffect } from "react";
import {
  CalendarCheck,
  CheckCircle,
  AlertTriangle,
  Clock,
  Bell,
  ArrowRight,
  BookOpen,
  ShieldCheck,
  Check,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { apiRequest } from "@/lib/api";

interface SubjectAttendance {
  subject_id: string;
  subject_code: string;
  subject_name: string;
  conducted_sessions?: number;
  attended_sessions?: number;
  conducted_hours?: number;
  attended_hours?: number;
  percentage?: number;
  attendance_percentage?: number;
  is_at_risk?: boolean;
  below_75?: boolean;
  classes_needed_to_recover?: number;
}

interface AttendanceResponse {
  student_id: string;
  student_number?: string;
  roll_number: string;
  overall_attendance_percentage?: number;
  overall_attendance_pct?: number;
  is_defaulter: boolean;
  classes_needed_to_recover: number;
  conducted_hours?: number;
  attended_hours?: number;
  subject_wise?: SubjectAttendance[];
  subjects?: SubjectAttendance[];
  daily_records?: {
    id: string;
    date: string;
    subject_code?: string;
    subject?: string;
    subject_name?: string;
    time_slot?: string;
    time?: string;
    status: string;
  }[];
}

interface AttendanceAlertItem {
  id: string;
  title: string;
  message: string;
  attendance_percentage: number;
  conducted_hours: number;
  attended_hours: number;
  classes_needed_to_recover: number;
  is_read: boolean;
  created_at: string;
}

interface WardItem {
  id: string;
  student_id: string;
  roll_number: string;
  name: string;
  relation: string;
  course: string;
  batch: string;
}

export function StudentDashboard() {
  const { user } = useAuth();
  const isParent = (user?.active_role || user?.role) === "PARENT";

  const [attendanceData, setAttendanceData] = useState<AttendanceResponse | null>(null);
  const [alerts, setAlerts] = useState<AttendanceAlertItem[]>([]);
  const [wards, setWards] = useState<WardItem[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (isParent) {
      loadParentWards();
    } else {
      loadStudentAttendance();
      loadAlerts();
    }
  }, [user, isParent]);

  useEffect(() => {
    if (isParent && selectedWardId) {
      loadWardAttendance(selectedWardId);
      loadAlerts();
    }
  }, [selectedWardId]);

  const loadStudentAttendance = async () => {
    setLoading(true);
    try {
      const data = await apiRequest<AttendanceResponse>("/student/attendance/");
      setAttendanceData(data);
    } catch (err) {
      console.error("Failed to load student attendance:", err);
    } finally {
      setLoading(false);
    }
  };

  const loadParentWards = async () => {
    setLoading(true);
    try {
      const wardList = await apiRequest<WardItem[]>("/parent/wards/");
      const list = Array.isArray(wardList) ? wardList : (wardList as any)?.results || [];
      setWards(list);
      if (list.length > 0) {
        setSelectedWardId(list[0].student_id || list[0].id);
      }
    } catch (err) {
      console.error("Failed to load parent wards:", err);
    } finally {
      setLoading(false);
    }
  };

  const loadWardAttendance = async (wardId: string) => {
    setLoading(true);
    try {
      const data = await apiRequest<AttendanceResponse>(`/parent/wards/${wardId}/attendance/`);
      setAttendanceData(data);
    } catch (err) {
      console.error("Failed to load ward attendance:", err);
    } finally {
      setLoading(false);
    }
  };

  const loadAlerts = async () => {
    try {
      const res = await apiRequest<{ results: AttendanceAlertItem[] } | AttendanceAlertItem[]>("/attendance/alerts/");
      const list = Array.isArray(res) ? res : res.results || [];
      setAlerts(list);
    } catch (err) {
      console.error("Failed to load alerts:", err);
    }
  };

  const handleMarkAlertRead = async (alertId: string) => {
    try {
      await apiRequest(`/attendance/alerts/${alertId}/mark-read/`, { method: "POST" });
      setAlerts((prev) => prev.map((a) => (a.id === alertId ? { ...a, is_read: true } : a)));
    } catch (err) {
      console.error("Failed to mark alert as read:", err);
    }
  };

  const overallPct =
    attendanceData?.overall_attendance_percentage ??
    attendanceData?.overall_attendance_pct ??
    100.0;
  const isDefaulter = attendanceData?.is_defaulter ?? overallPct < 75.0;
  const subjectsList = attendanceData?.subject_wise || attendanceData?.subjects || [];
  const recoveryClasses = attendanceData?.classes_needed_to_recover || 0;

  return (
    <div className="space-y-6">
      {/* Banner */}
      <div className="p-6 rounded-2xl bg-gradient-to-r from-slate-900/80 via-indigo-950/40 to-slate-900/80 border border-indigo-500/20 backdrop-blur-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="h-16 w-16 rounded-2xl bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 font-bold text-xl flex items-center justify-center shadow-inner">
              {isParent ? "W" : user?.first_name[0] || "S"}
              {isParent ? "D" : user?.last_name ? user.last_name[0] : ""}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <Badge variant="outline" className="text-xs border-indigo-500/40 text-indigo-300">
                  {isParent ? "Verified Ward Link" : `Roll # ${attendanceData?.roll_number || "Active"}`}
                </Badge>
                <span className="text-xs text-muted-foreground">{user?.college?.name || "Campus Administration"}</span>
              </div>
              <h1 className="text-2xl font-bold tracking-tight text-white mt-1">
                {isParent ? "Ward Attendance & 75% Risk Radar" : user?.full_name}
              </h1>
              <p className="text-xs text-slate-300 mt-0.5">
                {isParent
                  ? "Scoped parent portal monitoring ward period attendance and shortage alerts."
                  : "Monitor your mandatory 75% attendance radar, recovery classes, and subject breakdown."}
              </p>
            </div>
          </div>

          {/* Ward selector if parent has multiple wards */}
          {isParent && wards.length > 1 && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">Select Ward:</span>
              <select
                value={selectedWardId || ""}
                onChange={(e) => setSelectedWardId(e.target.value)}
                className="bg-secondary/80 border border-indigo-500/40 rounded-lg px-3 py-1.5 text-xs text-foreground font-semibold"
              >
                {wards.map((w) => (
                  <option key={w.id} value={w.student_id || w.id}>
                    {w.name} ({w.roll_number})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>

      {/* KPI Cards: Overall Attendance & 75% Risk Radar */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Attendance Gauge */}
        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Overall Attendance
            </CardTitle>
            <CalendarCheck className={`h-4 w-4 ${isDefaulter ? "text-red-400" : "text-emerald-400"}`} />
          </CardHeader>
          <CardContent>
            <div className={`text-3xl font-extrabold ${isDefaulter ? "text-red-400" : "text-emerald-400"}`}>
              {overallPct}%
            </div>
            <div className="mt-2">
              {isDefaulter ? (
                <Badge variant="destructive" className="text-[10px]">
                  Shortage Flagged (&lt; 75%)
                </Badge>
              ) : (
                <Badge variant="success" className="text-[10px]">
                  Eligible for Exams (Safe)
                </Badge>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Classes Needed to Recover */}
        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Recovery Classes
            </CardTitle>
            <Clock className="h-4 w-4 text-amber-400" />
          </CardHeader>
          <CardContent>
            <div className={`text-2xl font-bold ${recoveryClasses > 0 ? "text-amber-400" : "text-foreground"}`}>
              {recoveryClasses > 0 ? `${recoveryClasses} Classes` : "0 (On Track)"}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {recoveryClasses > 0
                ? "Consecutive classes to attend to reach 75%"
                : "Attendance is at or above mandatory 75%"}
            </p>
          </CardContent>
        </Card>

        {/* Conducted Hours */}
        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Conducted Hours
            </CardTitle>
            <BookOpen className="h-4 w-4 text-indigo-400" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-foreground">
              {attendanceData?.conducted_hours ?? "—"} hrs
            </div>
            <p className="text-xs text-muted-foreground mt-1">Combined lecture (1h) & lab (2h)</p>
          </CardContent>
        </Card>

        {/* Mandatory Requirement */}
        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Institutional Rule
            </CardTitle>
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-emerald-400">75.0% Minimum</div>
            <p className="text-xs text-muted-foreground mt-1">Mandatory university examination cutoff</p>
          </CardContent>
        </Card>
      </div>

      {/* Critical Shortage Alert Banner (if < 75%) */}
      {isDefaulter && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
          <div>
            <h4 className="text-sm font-bold text-red-400">75% Attendance Shortage Risk Warning</h4>
            <p className="text-xs text-slate-300 mt-1">
              Current attendance is <strong>{overallPct}%</strong>, which is below the mandatory 75% institutional requirement.
              {recoveryClasses > 0 && (
                <span> You must attend <strong>{recoveryClasses}</strong> upcoming consecutive sessions to recover examination eligibility.</span>
              )}
            </p>
          </div>
        </div>
      )}

      {/* In-App Attendance Alerts */}
      {alerts.length > 0 && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base font-semibold flex items-center gap-2">
                <Bell className="h-4 w-4 text-amber-400" />
                <span>Attendance Shortage Alerts</span>
              </CardTitle>
              <CardDescription>In-app alerts triggered when attendance crosses below 75%</CardDescription>
            </div>
            <Badge variant="outline" className="text-xs">
              {alerts.filter((a) => !a.is_read).length} Unread
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2">
            {alerts.map((al) => (
              <div
                key={al.id}
                className={`p-3 rounded-lg border flex items-center justify-between transition-all ${
                  al.is_read
                    ? "bg-secondary/20 border-border/30 opacity-70"
                    : "bg-red-500/10 border-red-500/30"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-foreground">{al.title}</span>
                    {!al.is_read && <Badge variant="destructive" className="text-[9px] py-0 px-1">New</Badge>}
                  </div>
                  <p className="text-xs text-muted-foreground mt-0.5">{al.message}</p>
                </div>
                {!al.is_read && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => handleMarkAlertRead(al.id)}
                    className="text-xs h-7 px-2 text-indigo-400 hover:text-white"
                  >
                    <Check className="h-3.5 w-3.5 mr-1" /> Mark Read
                  </Button>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Subject-Wise Attendance Breakdown */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base font-semibold">Subject-Wise Attendance Breakdown</CardTitle>
          <CardDescription>Running percentage across theory lectures and lab sessions</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-6 text-muted-foreground text-xs">Loading subjects...</div>
          ) : subjectsList.length === 0 ? (
            <div className="text-center py-6 text-muted-foreground text-xs">No subject records available.</div>
          ) : (
            <div className="space-y-4">
              {subjectsList.map((sub) => {
                const pct = sub.percentage ?? sub.attendance_percentage ?? 100.0;
                const isLow = sub.is_at_risk || sub.below_75 || pct < 75.0;
                return (
                  <div key={sub.subject_id} className="p-4 rounded-xl border border-border/50 bg-secondary/20 space-y-2">
                    <div className="flex items-center justify-between">
                      <div>
                        <h4 className="text-xs font-bold text-foreground">
                          {sub.subject_name} ({sub.subject_code})
                        </h4>
                        <p className="text-[11px] text-muted-foreground mt-0.5">
                          Conducted: {sub.conducted_hours ?? sub.conducted_sessions ?? 0} hrs • Attended: {sub.attended_hours ?? sub.attended_sessions ?? 0} hrs
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={`text-sm font-extrabold ${isLow ? "text-red-400" : "text-emerald-400"}`}>
                          {pct}%
                        </span>
                        {isLow ? (
                          <Badge variant="destructive" className="text-[10px]">
                            &lt; 75% Shortage
                          </Badge>
                        ) : (
                          <Badge variant="success" className="text-[10px]">
                            Safe
                          </Badge>
                        )}
                      </div>
                    </div>

                    {/* Progress Bar with 75% threshold marker */}
                    <div className="relative w-full h-2 rounded-full bg-secondary overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${isLow ? "bg-red-500" : "bg-emerald-500"}`}
                        style={{ width: `${Math.min(100, Math.max(0, pct))}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
