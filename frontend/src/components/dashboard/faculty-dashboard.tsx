"use client";

import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  CalendarCheck,
  CheckCircle,
  Clock,
  AlertTriangle,
  GraduationCap,
  Calendar,
  ArrowRight,
  LogOut,
  LogIn,
  CheckSquare,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { apiRequest } from "@/lib/api";

interface TimetableSession {
  id: string;
  subject_code: string;
  subject_name: string;
  semester_name: string;
  date: string;
  start_time: string;
  end_time: string;
  session_type: string;
  total_students: number;
  present_count: number;
  absent_count: number;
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

interface FacultyPunch {
  id: string;
  date: string;
  check_in: string | null;
  check_out: string | null;
  working_minutes: number;
  working_hours: string;
  status: string;
}

export function FacultyDashboard() {
  const { user } = useAuth();

  const [sessions, setSessions] = useState<TimetableSession[]>([]);
  const [defaulters, setDefaulters] = useState<DefaulterStudent[]>([]);
  const [todayPunch, setTodayPunch] = useState<FacultyPunch | null>(null);
  const [loading, setLoading] = useState(true);
  const [punchMsg, setPunchMsg] = useState<string | null>(null);

  useEffect(() => {
    loadFacultyData();
  }, [user]);

  const loadFacultyData = async () => {
    setLoading(true);
    try {
      // 1. Fetch Assigned Sessions for Today / Recent
      try {
        const sessRes = await apiRequest<{ results: TimetableSession[] } | TimetableSession[]>("/attendance/sessions/");
        const list = Array.isArray(sessRes) ? sessRes : sessRes.results || [];
        setSessions(list.slice(0, 5));
      } catch (err) {
        console.error("Failed to load faculty sessions:", err);
      }

      // 2. Fetch Class Defaulters (backend scopes strictly to classes assigned to this faculty)
      try {
        const defData = await apiRequest<DefaulterStudent[]>("/attendance/records/defaulters/");
        setDefaulters(Array.isArray(defData) ? defData : (defData as any)?.results || []);
      } catch (err) {
        console.error("Failed to load class defaulters:", err);
      }

      // 3. Fetch Today's Punch
      try {
        const pData = await apiRequest<FacultyPunch>("/attendance/faculty/today/");
        if (pData && pData.id) {
          setTodayPunch(pData);
        }
      } catch (err) {
        console.error("Failed to load punch:", err);
      }
    } finally {
      setLoading(false);
    }
  };

  const handlePunchIn = async () => {
    try {
      const punch = await apiRequest<FacultyPunch>("/attendance/faculty/check_in/", {
        method: "POST",
        body: JSON.stringify({ punch_source: "WEB_PORTAL" }),
      });
      setTodayPunch(punch);
      setPunchMsg("Punch-in recorded successfully!");
      setTimeout(() => setPunchMsg(null), 3000);
    } catch (err: any) {
      console.error("Punch in failed:", err);
    }
  };

  const handlePunchOut = async () => {
    try {
      const punch = await apiRequest<FacultyPunch>("/attendance/faculty/check_out/", {
        method: "POST",
      });
      setTodayPunch(punch);
      setPunchMsg(`Punch-out recorded! Working duration: ${punch.working_hours}`);
      setTimeout(() => setPunchMsg(null), 4000);
    } catch (err: any) {
      console.error("Punch out failed:", err);
    }
  };

  return (
    <div className="space-y-6">
      {/* Banner */}
      <div className="p-6 rounded-2xl bg-gradient-to-r from-indigo-950/70 via-slate-900/60 to-purple-950/60 border border-indigo-500/30 backdrop-blur-xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="text-xs border-indigo-500/40 text-indigo-300">
                👨‍🏫 Faculty Command • Period Attendance
              </Badge>
              <span className="text-xs text-muted-foreground">{user?.college?.name || "Campus Administration"}</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-white mt-1">
              Welcome, {user?.first_name} {user?.last_name}!
            </h1>
            <p className="text-sm text-slate-300 mt-0.5">
              Conduct scheduled period attendances, perform audited corrections, and monitor class 75% attendance risk radar.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link to="/dashboard/attendance">
              <Button size="sm" variant="gradient" className="text-xs">
                <CheckSquare className="h-4 w-4 mr-1.5" /> Mark Period Attendance
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {punchMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs">
          {punchMsg}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Class Defaulters (&lt; 75%)
            </CardTitle>
            <AlertTriangle className="h-4 w-4 text-red-400" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-red-400">{defaulters.length}</div>
            <p className="text-xs text-muted-foreground mt-1">Students at risk in your assigned classes</p>
          </CardContent>
        </Card>

        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Scheduled Periods
            </CardTitle>
            <CalendarCheck className="h-4 w-4 text-indigo-400" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{sessions.length}</div>
            <p className="text-xs text-muted-foreground mt-1">Active assigned teaching periods</p>
          </CardContent>
        </Card>

        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Attendance Rule
            </CardTitle>
            <CheckCircle className="h-4 w-4 text-emerald-400" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-emerald-400">75.0% Mandatory</div>
            <p className="text-xs text-muted-foreground mt-1">Strict minimum for exam eligibility</p>
          </CardContent>
        </Card>

        <Card className="glass-panel-hover">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase text-muted-foreground">
              Daily Attendance Punch
            </CardTitle>
            <Clock className="h-4 w-4 text-purple-400" />
          </CardHeader>
          <CardContent>
            {todayPunch?.check_in ? (
              <div>
                <Badge variant="success" className="text-[10px]">
                  In: {todayPunch.check_in.slice(0, 5)}
                  {todayPunch.check_out ? ` • Out: ${todayPunch.check_out.slice(0, 5)}` : ""}
                </Badge>
                {!todayPunch.check_out && (
                  <Button size="sm" variant="outline" onClick={handlePunchOut} className="mt-2 text-[10px] h-6 px-2">
                    <LogOut className="h-3 w-3 mr-1" /> Punch Out
                  </Button>
                )}
              </div>
            ) : (
              <Button size="sm" variant="outline" onClick={handlePunchIn} className="mt-1 text-xs">
                <LogIn className="h-3.5 w-3.5 mr-1" /> Clock In (Web)
              </Button>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Main Grid: Today's Schedule & Class Risk List */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Today's Timetable */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">Today's Class Schedule</CardTitle>
              <CardDescription>Your assigned teaching periods</CardDescription>
            </div>
            <Link to="/dashboard/attendance">
              <Button size="sm" variant="outline" className="text-xs">
                View All
              </Button>
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {loading ? (
              <div className="text-center py-6 text-muted-foreground text-xs">Loading periods...</div>
            ) : sessions.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground text-xs">
                No active timetable sessions recorded for today.
              </div>
            ) : (
              sessions.map((sess) => (
                <div
                  key={sess.id}
                  className="p-3.5 rounded-xl border border-border/60 bg-secondary/30 flex items-center justify-between hover:border-indigo-500/40 transition-all"
                >
                  <div className="flex items-center gap-3">
                    <div className="h-9 w-9 rounded-lg bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center shrink-0">
                      <Clock className="h-4 w-4" />
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-foreground">
                        {sess.subject_name || sess.subject_code} ({sess.subject_code})
                      </h4>
                      <p className="text-[11px] text-muted-foreground mt-0.5">
                        {sess.semester_name || "Semester 3"} • {sess.session_type}
                      </p>
                      <span className="text-[10px] text-indigo-300 font-medium">
                        {sess.start_time?.slice(0, 5)} - {sess.end_time?.slice(0, 5)} • {sess.date}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {sess.total_students > 0 ? (
                      <Badge variant="outline" className="text-[10px] border-emerald-500/40 text-emerald-300">
                        Marked ({sess.present_count} P / {sess.absent_count} A)
                      </Badge>
                    ) : (
                      <Badge variant="secondary" className="text-[10px]">
                        Pending
                      </Badge>
                    )}
                    <Link to="/dashboard/attendance">
                      <Button size="sm" variant="ghost" className="h-7 text-xs px-2 text-indigo-400 hover:text-white">
                        Mark
                      </Button>
                    </Link>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Assigned Class 75% Risk Radar */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">Assigned Class Risk Radar</CardTitle>
              <CardDescription>Students below 75% in your assigned sections</CardDescription>
            </div>
            <Badge variant="destructive" className="text-xs">
              {defaulters.length} At Risk
            </Badge>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="text-center py-6 text-muted-foreground text-xs">Loading risk list...</div>
            ) : defaulters.length === 0 ? (
              <div className="text-center py-8 text-emerald-400 text-sm font-semibold flex flex-col items-center gap-2">
                <CheckCircle className="h-8 w-8" />
                <span>All students in your assigned classes are maintaining ≥ 75% attendance!</span>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-secondary/40 text-muted-foreground border-b border-border/40">
                    <tr>
                      <th className="p-2.5">Student</th>
                      <th className="p-2.5">Roll No</th>
                      <th className="p-2.5">Attendance</th>
                      <th className="p-2.5">Recovery Needed</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/20">
                    {defaulters.map((d) => (
                      <tr key={d.student_id} className="hover:bg-secondary/20">
                        <td className="p-2.5 font-semibold text-foreground">{d.student_name}</td>
                        <td className="p-2.5 font-mono text-[11px]">{d.roll_number}</td>
                        <td className="p-2.5">
                          <Badge variant="destructive">{d.attendance_percentage}%</Badge>
                        </td>
                        <td className="p-2.5 text-amber-400 font-medium">
                          Must attend {d.classes_needed_to_recover} classes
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
    </div>
  );
}
