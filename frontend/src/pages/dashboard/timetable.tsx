"use client";

import React, { useState, useEffect } from "react";
import {
  Calendar,
  Clock,
  MapPin,
  BookOpen,
  UserCheck,
  Plus,
  Edit2,
  Trash2,
  CheckCircle,
  AlertCircle,
  X,
  Layers,
  Sparkles,
  Filter,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface TimetableItem {
  id: string;
  course: string;
  course_code: string;
  batch: string;
  batch_name: string;
  semester: string;
  subject: string;
  subject_name: string;
  subject_code: string;
  faculty: string;
  faculty_name: string;
  day_of_week: number;
  day_name: string;
  start_time: string;
  end_time: string;
  room: string;
}

interface CourseOption {
  id: string;
  name: string;
  code: string;
}

interface BatchOption {
  id: string;
  name: string;
  course?: string;
}

interface SemesterOption {
  id: string;
  name?: string;
  semester_number?: number;
  batch?: string;
}

interface SubjectOption {
  id: string;
  name: string;
  code: string;
  course?: string;
}

interface FacultyOption {
  id: string;
  faculty_number?: string;
  user?: {
    first_name?: string;
    last_name?: string;
    email?: string;
  };
  department?: {
    id: string;
    name: string;
    code: string;
  };
}

const DAYS = [
  { id: 1, name: "Monday" },
  { id: 2, name: "Tuesday" },
  { id: 3, name: "Wednesday" },
  { id: 4, name: "Thursday" },
  { id: 5, name: "Friday" },
  { id: 6, name: "Saturday" },
];

export default function TimetablePage() {
  const { user } = useAuth();
  const activeRole = user?.active_role || user?.role;
  const isHOD = activeRole === "HOD";
  const isPrincipal = activeRole === "PRINCIPAL";
  const canManageTimetable = isHOD || isPrincipal;

  const [selectedDay, setSelectedDay] = useState<number>(() => {
    const today = new Date().getDay(); // 0 is Sun, 1 is Mon...
    return today >= 1 && today <= 6 ? today : 1;
  });
  const [selectedFacultyFilter, setSelectedFacultyFilter] = useState<string>("all");
  const [schedule, setSchedule] = useState<TimetableItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Dynamic Options for HOD/Principal authoring
  const [courses, setCourses] = useState<CourseOption[]>([]);
  const [batches, setBatches] = useState<BatchOption[]>([]);
  const [semesters, setSemesters] = useState<SemesterOption[]>([]);
  const [subjects, setSubjects] = useState<SubjectOption[]>([]);
  const [faculties, setFaculties] = useState<FacultyOption[]>([]);

  // Modal State for Create / Edit
  const [showModal, setShowModal] = useState(false);
  const [editingSlotId, setEditingSlotId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    course: "",
    batch: "",
    semester: "",
    subject: "",
    faculty: "",
    day_of_week: 1,
    start_time: "09:00",
    end_time: "10:00",
    room: "Hall 301",
  });

  // Load dropdown options when HOD or Principal views timetable
  useEffect(() => {
    if (canManageTimetable) {
      loadOptions();
    }
  }, [canManageTimetable, activeRole]);

  const loadOptions = async () => {
    try {
      const [coursesRes, batchesRes, semsRes, subsRes, facsRes] = await Promise.all([
        apiRequest<{ results: CourseOption[] } | CourseOption[]>("/academics/courses/"),
        apiRequest<{ results: BatchOption[] } | BatchOption[]>("/academics/batches/"),
        apiRequest<{ results: SemesterOption[] } | SemesterOption[]>("/academics/semesters/"),
        apiRequest<{ results: SubjectOption[] } | SubjectOption[]>("/academics/subjects/"),
        apiRequest<{ results: FacultyOption[] } | FacultyOption[]>("/faculty/"),
      ]);

      const cList = Array.isArray(coursesRes) ? coursesRes : coursesRes?.results || [];
      const bList = Array.isArray(batchesRes) ? batchesRes : batchesRes?.results || [];
      const semList = Array.isArray(semsRes) ? semsRes : semsRes?.results || [];
      const subList = Array.isArray(subsRes) ? subsRes : subsRes?.results || [];
      const fList = Array.isArray(facsRes) ? facsRes : facsRes?.results || [];

      setCourses(cList);
      setBatches(bList);
      setSemesters(semList);
      setSubjects(subList);
      setFaculties(fList);
    } catch (err) {
      console.error("Failed to load academic options for timetable authoring", err);
    }
  };

  const loadSchedule = async () => {
    try {
      setLoading(true);
      let url = `/academics/timetable/?day_of_week=${selectedDay}`;
      if (selectedFacultyFilter && selectedFacultyFilter !== "all") {
        url += `&faculty_id=${selectedFacultyFilter}`;
      }
      const data = await apiRequest<{ results: TimetableItem[] } | TimetableItem[]>(url);
      const list = Array.isArray(data) ? data : data?.results || [];
      setSchedule(list);
    } catch (err) {
      console.error("Failed to load schedule", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSchedule();
  }, [selectedDay, selectedFacultyFilter, activeRole]);

  const handleOpenCreate = () => {
    setEditingSlotId(null);
    setFormError(null);
    setFormData({
      course: courses[0]?.id || "",
      batch: batches[0]?.id || "",
      semester: semesters[0]?.id || "",
      subject: subjects[0]?.id || "",
      faculty: (selectedFacultyFilter !== "all" ? selectedFacultyFilter : faculties[0]?.id) || "",
      day_of_week: selectedDay,
      start_time: "09:00",
      end_time: "10:00",
      room: "Hall 301",
    });
    setShowModal(true);
  };

  const handleOpenEdit = (slot: TimetableItem) => {
    setEditingSlotId(slot.id);
    setFormError(null);
    setFormData({
      course: slot.course || courses[0]?.id || "",
      batch: slot.batch || batches[0]?.id || "",
      semester: slot.semester || semesters[0]?.id || "",
      subject: slot.subject || subjects[0]?.id || "",
      faculty: slot.faculty || faculties[0]?.id || "",
      day_of_week: slot.day_of_week || selectedDay,
      start_time: slot.start_time?.slice(0, 5) || "09:00",
      end_time: slot.end_time?.slice(0, 5) || "10:00",
      room: slot.room || "Hall 301",
    });
    setShowModal(true);
  };

  const handleDeleteSlot = async (slotId: string) => {
    if (!confirm("Are you sure you want to remove this timetable slot?")) return;
    try {
      await apiRequest(`/academics/timetable/${slotId}/`, {
        method: "DELETE",
      });
      setSuccessMessage("Timetable slot removed successfully.");
      setTimeout(() => setSuccessMessage(null), 3000);
      loadSchedule();
    } catch (err: any) {
      console.error("Failed to delete slot", err);
      alert(err.message || "Failed to delete timetable slot.");
    }
  };

  const handleSaveSlot = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    try {
      setSubmitting(true);
      const payload: Record<string, any> = {
        batch: formData.batch,
        subject: formData.subject,
        faculty: formData.faculty,
        day_of_week: formData.day_of_week,
        start_time: formData.start_time,
        end_time: formData.end_time,
        room: formData.room,
      };
      if (formData.course) payload.course = formData.course;
      if (formData.semester) payload.semester = formData.semester;

      if (editingSlotId) {
        await apiRequest(`/academics/timetable/${editingSlotId}/`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setSuccessMessage("Timetable slot updated successfully.");
      } else {
        await apiRequest("/academics/timetable/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMessage("New timetable slot created successfully for faculty.");
      }
      setShowModal(false);
      setTimeout(() => setSuccessMessage(null), 3500);
      loadSchedule();
    } catch (err: any) {
      console.error("Failed to save slot", err);
      setFormError(err.message || "Failed to save timetable slot. Please verify assigned parameters.");
    } finally {
      setSubmitting(false);
    }
  };

  const currentDayName = DAYS.find((d) => d.id === selectedDay)?.name || "Selected Day";

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-foreground flex items-center gap-2.5">
              <Calendar className="h-7 w-7 text-indigo-400" />
              Faculty & Class Timetable
            </h1>
            {isHOD && (
              <Badge variant="outline" className="text-[10px] border-cyan-500/40 text-cyan-300">
                HOD Timetable Governance
              </Badge>
            )}
            {isPrincipal && (
              <Badge variant="outline" className="text-[10px] border-purple-500/40 text-purple-300">
                Campus Overview
              </Badge>
            )}
          </div>
          <p className="text-xs text-muted-foreground mt-0.5">
            {isHOD
              ? "Author, allocate, edit, and organize teaching schedules and lab sessions across all faculty in your department."
              : activeRole === "FACULTY"
              ? "Your personal teaching schedule, lab practicals, and allocated lecture halls."
              : "Weekly lecture sessions, lab practicals, and room allocations."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* CREATE TIMETABLE OPTION FOR HOD / PRINCIPAL */}
          {canManageTimetable && (
            <button
              type="button"
              id="create-timetable-btn"
              onClick={handleOpenCreate}
              className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold flex items-center gap-2 shadow-md shadow-indigo-600/20 transition-all cursor-pointer"
            >
              <Plus className="h-4 w-4" />
              <span>Create Timetable Slot</span>
            </button>
          )}

          <Badge variant="secondary" className="text-xs">
            {schedule.length} Sessions on {currentDayName}
          </Badge>
        </div>
      </div>

      {/* Notification Toast */}
      {successMessage && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2.5 animate-in fade-in">
          <CheckCircle className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{successMessage}</span>
        </div>
      )}

      {/* Filters & Day Selector Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-2 rounded-2xl bg-secondary/40 border border-border/60">
        {/* Day Selector Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          {DAYS.map((d) => {
            const isSelected = selectedDay === d.id;
            return (
              <button
                key={d.id}
                onClick={() => setSelectedDay(d.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                  isSelected
                    ? "bg-primary text-white shadow-md shadow-indigo-500/25 scale-[1.02]"
                    : "text-muted-foreground hover:text-foreground hover:bg-secondary/60"
                }`}
              >
                {d.name}
              </button>
            );
          })}
        </div>

        {/* Faculty Filter Dropdown for HOD / Principal */}
        {canManageTimetable && faculties.length > 0 && (
          <div className="flex items-center gap-2 px-2">
            <Filter className="h-3.5 w-3.5 text-indigo-400" />
            <span className="text-xs text-muted-foreground font-medium">Faculty:</span>
            <select
              value={selectedFacultyFilter}
              onChange={(e) => setSelectedFacultyFilter(e.target.value)}
              className="bg-card border border-border text-xs rounded-lg px-2.5 py-1.5 text-foreground focus:outline-none focus:ring-1 focus:ring-indigo-500 max-w-[220px]"
            >
              <option value="all">All Faculty ({faculties.length})</option>
              {faculties.map((f) => {
                const name = f.user ? `${f.user.first_name || ""} ${f.user.last_name || ""}`.trim() : f.faculty_number;
                return (
                  <option key={f.id} value={f.id}>
                    {name} ({f.faculty_number || "Faculty"})
                  </option>
                );
              })}
            </select>
          </div>
        )}
      </div>

      {/* Schedule Timeline Cards */}
      <div className="space-y-3">
        {loading ? (
          <div className="p-12 text-center text-muted-foreground">
            <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent mr-2 align-middle" />
            Loading Timetable Schedule...
          </div>
        ) : schedule.length === 0 ? (
          <Card className="glass-panel text-center p-10 space-y-3">
            <Calendar className="h-10 w-10 text-muted-foreground/40 mx-auto" />
            <div>
              <p className="text-sm font-semibold text-foreground">No Classes Scheduled</p>
              <p className="text-xs text-muted-foreground mt-0.5">
                There are no scheduled lectures or labs for {currentDayName}
                {selectedFacultyFilter !== "all" ? " for this faculty member." : "."}
              </p>
            </div>
            {canManageTimetable && (
              <Button size="sm" variant="gradient" onClick={handleOpenCreate} className="text-xs">
                <Plus className="h-3.5 w-3.5 mr-1" /> Add Timetable Slot for {currentDayName}
              </Button>
            )}
          </Card>
        ) : (
          schedule.map((slot, idx) => (
            <Card key={slot.id} className="glass-panel-hover">
              <CardContent className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="flex items-start gap-3.5">
                  <div className="h-12 w-12 rounded-xl bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 font-bold flex flex-col items-center justify-center shrink-0">
                    <span className="text-[10px] text-indigo-400 font-semibold uppercase">Slot</span>
                    <span className="text-sm font-extrabold leading-none">#{idx + 1}</span>
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline" className="text-[10px] border-indigo-500/40 text-indigo-300">
                        {slot.subject_code}
                      </Badge>
                      <span className="text-xs text-muted-foreground font-medium">{slot.course_code}</span>
                      <span className="text-[10px] text-muted-foreground">({slot.batch_name})</span>
                    </div>
                    <h3 className="text-sm font-bold text-foreground mt-0.5">
                      {slot.subject_name}
                    </h3>
                    <div className="flex flex-wrap items-center gap-3 mt-1.5 text-xs text-slate-300">
                      <span className="flex items-center gap-1">
                        <UserCheck className="h-3.5 w-3.5 text-teal-400" />
                        <strong className="text-foreground">{slot.faculty_name}</strong>
                      </span>
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-indigo-400" />
                        {slot.start_time?.slice(0, 5)} - {slot.end_time?.slice(0, 5)}
                      </span>
                      <span className="flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5 text-amber-400" />
                        {slot.room}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 self-end md:self-center">
                  {canManageTimetable ? (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleOpenEdit(slot)}
                        className="px-2.5 py-1.5 rounded-lg bg-secondary/80 hover:bg-secondary text-foreground text-xs font-semibold border border-border flex items-center gap-1 transition-colors cursor-pointer"
                        title="Edit Timetable Slot"
                      >
                        <Edit2 className="h-3.5 w-3.5 text-indigo-400" />
                        <span>Edit</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSlot(slot.id)}
                        className="px-2.5 py-1.5 rounded-lg bg-red-500/10 hover:bg-red-500/20 text-red-400 text-xs font-semibold border border-red-500/30 flex items-center gap-1 transition-colors cursor-pointer"
                        title="Delete Timetable Slot"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </button>
                    </div>
                  ) : (
                    <Badge variant="secondary" className="text-xs bg-secondary/80">
                      Scheduled Session
                    </Badge>
                  )}
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>

      {/* =========================================================================
          CREATE / EDIT TIMETABLE SLOT MODAL (HOD / PRINCIPAL)
         ========================================================================= */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-card border border-border/80 rounded-2xl w-full max-w-lg p-6 shadow-2xl animate-in fade-in zoom-in-95 max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between border-b border-border/60 pb-3">
              <div>
                <h3 className="text-base font-bold text-foreground">
                  {editingSlotId ? "Edit Timetable Slot" : "Create Timetable Slot for Faculty"}
                </h3>
                <p className="text-xs text-muted-foreground">
                  Assign academic subject, faculty instructor, time slot, and lecture room.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="text-muted-foreground hover:text-foreground text-sm cursor-pointer"
              >
                ✕
              </button>
            </div>

            {formError && (
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-xs flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleSaveSlot} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="font-semibold block mb-1 text-foreground">Day of Week *</label>
                  <select
                    value={formData.day_of_week}
                    onChange={(e) => setFormData({ ...formData, day_of_week: parseInt(e.target.value) })}
                    className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {DAYS.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="font-semibold block mb-1 text-foreground">Batch / Class *</label>
                  <select
                    required
                    value={formData.batch}
                    onChange={(e) => setFormData({ ...formData, batch: e.target.value })}
                    className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="">Select Batch...</option>
                    {batches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="font-semibold block mb-1 text-foreground">Subject / Course Module *</label>
                <select
                  required
                  value={formData.subject}
                  onChange={(e) => setFormData({ ...formData, subject: e.target.value })}
                  className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="">Select Subject...</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.code}: {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="font-semibold block mb-1 text-foreground">Allocated Faculty Instructor *</label>
                <select
                  required
                  value={formData.faculty}
                  onChange={(e) => setFormData({ ...formData, faculty: e.target.value })}
                  className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="">Select Faculty...</option>
                  {faculties.map((f) => {
                    const name = f.user ? `${f.user.first_name || ""} ${f.user.last_name || ""}`.trim() : f.faculty_number;
                    return (
                      <option key={f.id} value={f.id}>
                        {name} ({f.faculty_number || "Faculty"})
                      </option>
                    );
                  })}
                </select>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="font-semibold block mb-1 text-foreground">Start Time *</label>
                  <input
                    type="time"
                    required
                    value={formData.start_time}
                    onChange={(e) => setFormData({ ...formData, start_time: e.target.value })}
                    className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div>
                  <label className="font-semibold block mb-1 text-foreground">End Time *</label>
                  <input
                    type="time"
                    required
                    value={formData.end_time}
                    onChange={(e) => setFormData({ ...formData, end_time: e.target.value })}
                    className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div>
                  <label className="font-semibold block mb-1 text-foreground">Room / Lab *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Hall 301, Lab 2"
                    value={formData.room}
                    onChange={(e) => setFormData({ ...formData, room: e.target.value })}
                    className="w-full bg-secondary/60 border border-border rounded-lg px-3 py-2 text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border/60">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setShowModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  disabled={submitting}
                  className="bg-indigo-600 hover:bg-indigo-500 text-white font-semibold"
                >
                  {submitting ? "Saving..." : editingSlotId ? "Update Slot" : "Create Slot"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
