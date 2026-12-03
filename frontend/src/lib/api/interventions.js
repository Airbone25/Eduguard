import { api } from "./client";
import { allPages } from "./pagination";

export const interventionApi = {
  list: (studentId, courseId, signal) =>
    allPages(
      `/teacher/students/${encodeURIComponent(studentId)}/interventions?course_offering_id=${encodeURIComponent(courseId)}`,
      signal,
    ),
  all: (courseId, status, signal) =>
    allPages(
      `/teacher/interventions?${new URLSearchParams({
        ...(courseId ? { course_offering_id: courseId } : {}),
        ...(status ? { status } : {}),
      })}`,
      signal,
    ),
  create: (studentId, courseId, values, predictionId) => {
    const goalDefinition = {};
    if (values.attendance_target !== "" && values.attendance_target != null)
      goalDefinition.attendance_target = Number(values.attendance_target);
    if (values.assessment_avg_score_target !== "" && values.assessment_avg_score_target != null)
      goalDefinition.assessment_avg_score_target = Number(values.assessment_avg_score_target);
    return api(`/teacher/students/${encodeURIComponent(studentId)}/interventions`, {
      method: "POST",
      body: JSON.stringify({
        course_offering_id: courseId,
        prediction_id: predictionId || null,
        title: values.title,
        template_id: values.template_id || null,
        start_date: values.start_date,
        review_date: values.review_date || null,
        frequency: values.frequency || null,
        visibility_to_student: Boolean(values.visibility_to_student),
        goal_definition: goalDefinition,
        plan_steps: (values.plan_steps || []).filter(
          (step) =>
            step && (typeof step === "string" ? step.trim() : step.title?.trim()),
        ),
        success_metric: values.success_metric || null,
      }),
    });
  },
  patch: (id, body) =>
    api(`/teacher/interventions/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  complete: (id) =>
    api(`/teacher/interventions/${encodeURIComponent(id)}/complete`, {
      method: "POST",
    }),
  completeAction: (id, actionId, evidence) =>
    api(
      `/teacher/interventions/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/complete`,
      {
        method: "POST",
        body: JSON.stringify({ evidence: evidence || null }),
      },
    ),
  patchAction: (id, actionId, body) =>
    api(
      `/teacher/interventions/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      },
    ),
  recordOutcome: (id, values) => {
    const body = {};
    const hasAttendance =
      values.attendance_before !== "" &&
      values.attendance_before != null &&
      values.attendance_after !== "" &&
      values.attendance_after != null;
    const hasScore =
      values.score_before !== "" &&
      values.score_before != null &&
      values.score_after !== "" &&
      values.score_after != null;
    if (hasAttendance) {
      body.attendance_before = Number(values.attendance_before);
      body.attendance_after = Number(values.attendance_after);
    }
    if (hasScore) {
      body.score_before = Number(values.score_before);
      body.score_after = Number(values.score_after);
    }
    return api(`/teacher/interventions/${encodeURIComponent(id)}/outcome`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  outcomes: (courseId, signal) =>
    allPages(
      `/teacher/intervention-outcomes?${new URLSearchParams(
        courseId ? { course_offering_id: courseId } : {},
      )}`,
      signal,
    ),
  reminders: (courseId) =>
    api(
      `/teacher/intervention-reminders?${new URLSearchParams(
        courseId ? { course_offering_id: courseId } : {},
      )}`,
    ),
  updates: (id, signal) =>
    allPages(`/teacher/interventions/${encodeURIComponent(id)}/updates`, signal),
  note: (id, note) =>
    api(`/teacher/interventions/${encodeURIComponent(id)}/updates`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
};
