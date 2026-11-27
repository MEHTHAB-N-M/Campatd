"use client";

import React from "react";
import { useAuth } from "@/lib/auth";
import { AdminDashboard } from "@/components/dashboard/admin-dashboard";
import { FacultyDashboard } from "@/components/dashboard/faculty-dashboard";
import { StudentDashboard } from "@/components/dashboard/student-dashboard";

import { Navigate } from "react-router-dom";

export default function DashboardPage() {
  const { user } = useAuth();

  if (!user) return null;

  const activeRole = user.active_role || user.role;

  switch (activeRole) {
    case "STUDENT":
    case "PARENT":
      return <StudentDashboard />;
    case "FACULTY":
      return <FacultyDashboard />;
    case "HOD":
    case "PRINCIPAL":
    case "SUPER_ADMIN":
    default:
      return <AdminDashboard />;
  }
}
