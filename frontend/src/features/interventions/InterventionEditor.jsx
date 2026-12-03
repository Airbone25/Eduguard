import React, { useState } from "react";
import { Modal } from "@/components/common/Modal";
import { interventionApi } from "@/lib/api/interventions";
import { today } from "@/features/progress/metrics";

const ACTION_TYPES = [
  "check_in",
  "contact",
  "practice",
  "meeting",
  "reminder",
  "review",
  "custom",
];

function asAction(step, index) {
  if (typeof step === "string")
    return {
      id: `draft-${index}`,
      title: step,
      type: "custom",
      owner: "teacher",
      status: "pending",
    };
  return {
    id: step.id || `draft-${index}`,
    title: step.title || "",
    type: step.type || "custom",
    owner: step.owner || "teacher",
    status: step.status || "pending",
    due_date: step.due_date || "",
    cadence: step.cadence || "",
    metric_key: step.metric_key || null,
    offset_days: step.offset_days ?? null,
    block: step.block || null,
    source: step.source || null,
  };
}

export function InterventionEditor({
  studentId,
  courseId,
  prediction,
  initial,
  recommendation: recommendationProp = null,
  templateId = "",
  onClose,
  onSaved,
}) {
  const recommendation =
    recommendationProp ||
    prediction?.recommendations?.find((r) => r.template_id === templateId) ||
    null;

  const [title, setTitle] = useState(initial?.title || recommendation?.name || "");
  const [selectedTemplate] = useState(initial?.template_id || templateId || "");
  const [startDate, setStartDate] = useState(initial?.start_date || today());
  const [reviewDate, setReviewDate] = useState(initial?.review_date || "");
  const [frequency, setFrequency] = useState(initial?.frequency || "");
  const defaultGoals = recommendation?.default_goal_definition || {};
  const [attendanceTarget, setAttendanceTarget] = useState(
    initial?.goal_definition?.attendance_target ?? defaultGoals.attendance_target ?? "",
  );
  const [scoreTarget, setScoreTarget] = useState(
    initial?.goal_definition?.assessment_avg_score_target ??
      defaultGoals.assessment_avg_score_target ??
      "",
  );
  const [visibleToStudent, setVisibleToStudent] = useState(
    initial?.visibility_to_student ?? true,
  );
  const [planSteps, setPlanSteps] = useState(() => {
    const source = initial?.plan_steps?.length
      ? initial.plan_steps
      : recommendation?.actions?.length
        ? recommendation.actions
        : recommendation?.steps || [];
    return source.map(asAction);
  });
  const [successMetric, setSuccessMetric] = useState(
    initial?.success_metric || recommendation?.success_metric || "",
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) {
      setError("Please provide a title for this support plan.");
      return;
    }
    setSubmitting(true);
    setError("");

    try {
      const actions = planSteps
        .filter((step) => step.title?.trim())
        .map((step, index) => ({
          id: step.id || `draft-${index}`,
          title: step.title.trim(),
          type: step.type || "custom",
          owner: step.owner || "teacher",
          status: step.status || "pending",
          ...(step.due_date ? { due_date: step.due_date } : {}),
          ...(step.cadence ? { cadence: step.cadence } : {}),
          ...(step.metric_key ? { metric_key: step.metric_key } : {}),
          ...(step.offset_days != null ? { offset_days: step.offset_days } : {}),
          ...(step.block ? { block: step.block } : {}),
          ...(step.source ? { source: step.source } : {}),
        }));
      const payload = {
        title: title.trim(),
        template_id: selectedTemplate || null,
        start_date: startDate,
        review_date: reviewDate || null,
        frequency: frequency.trim() || null,
        attendance_target: attendanceTarget ? Number(attendanceTarget) : null,
        assessment_avg_score_target: scoreTarget ? Number(scoreTarget) : null,
        visibility_to_student: visibleToStudent,
        plan_steps: actions,
        success_metric: successMetric.trim() || null,
      };

      if (initial) {
        const goalDefinition = {};
        if (payload.attendance_target != null)
          goalDefinition.attendance_target = payload.attendance_target;
        if (payload.assessment_avg_score_target != null)
          goalDefinition.assessment_avg_score_target = payload.assessment_avg_score_target;
        const patch = {
          title: payload.title,
          frequency: payload.frequency || "",
          visibility_to_student: payload.visibility_to_student,
          goal_definition: goalDefinition,
          plan_steps: actions,
        };
        if (payload.review_date) patch.review_date = payload.review_date;
        await interventionApi.patch(initial.id, patch);
      } else {
        await interventionApi.create(
          studentId,
          courseId,
          payload,
          prediction?.id,
        );
      }

      onSaved();
      onClose();
    } catch (err) {
      setError(err?.message || "Failed to save support plan.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open
      onOpenChange={(open) => !submitting && onClose()}
      title={initial ? "Edit Support Plan" : "Create a support plan"}
      description="Define measurable goals and check-in schedules to support this student."
    >
      <form onSubmit={handleSubmit} className="space-y-4 text-xs">
        {error && (
          <div
            role="alert"
            className="p-2.5 rounded bg-red-50 text-red-700 border border-red-200"
          >
            {error}
          </div>
        )}

        {recommendation && (
          <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-950">
            <p className="font-bold mb-1">
              {recommendation.source === "dynamic_rules" ? "Personalized from student signals" : "Template guidance"}
            </p>
            <p className="text-[11px] text-amber-900 mb-1">{recommendation.reason}</p>
            {!!recommendation.focus_areas?.length && (
              <p className="text-[11px] font-mono text-amber-800">
                Focus: {recommendation.focus_areas.join(", ").replace(/_/g, " ")}
              </p>
            )}
          </div>
        )}

        <div>
          <label
            htmlFor="field-plan-title"
            className="block font-semibold text-slate-700 mb-1"
          >
            Plan Title
          </label>
          <input
            id="field-plan-title"
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Weekly Math Attendance & Peer Tutoring Check-in"
            className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label
              htmlFor="field-start-date"
              className="block font-semibold text-slate-700 mb-1"
            >
              Start Date
            </label>
            <input
              id="field-start-date"
              type="date"
              required
              value={startDate}
              readOnly={Boolean(initial)}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
            />
          </div>
          <div>
            <label
              htmlFor="field-review-date-optional"
              className="block font-semibold text-slate-700 mb-1"
            >
              Review Date (optional)
            </label>
            <input
              id="field-review-date-optional"
              type="date"
              value={reviewDate}
              onChange={(e) => setReviewDate(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
            />
          </div>
        </div>

        <div>
          <label htmlFor="field-check-in-cadence" className="block font-semibold text-slate-700 mb-1">
            Check-in schedule
          </label>
          <input
            id="field-check-in-cadence"
            type="text"
            value={frequency}
            onChange={(e) => setFrequency(e.target.value)}
            placeholder="e.g. Twice weekly, Monday & Thursday afternoon"
            className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 bg-slate-50 border border-slate-200/80 rounded-lg">
          <div>
            <label htmlFor="field-attendance-target" className="block font-semibold text-slate-700 mb-1">
              Attendance Target (%)
            </label>
            <input
              id="field-attendance-target"
              type="number" min="0" max="100"
              value={attendanceTarget}
              onChange={(e) => setAttendanceTarget(e.target.value)}
              placeholder="e.g. 85"
              className="w-full px-3 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs font-mono"
            />
          </div>
          <div>
            <label htmlFor="field-assessment-score-target" className="block font-semibold text-slate-700 mb-1">
              Assessment Score Target (%)
            </label>
            <input
              id="field-assessment-score-target"
              type="number" min="0" max="100"
              value={scoreTarget}
              onChange={(e) => setScoreTarget(e.target.value)}
              placeholder="e.g. 70"
              className="w-full px-3 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs font-mono"
            />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block font-semibold text-slate-700">Action steps</label>
            <button type="button" onClick={() => setPlanSteps([...planSteps, asAction("", planSteps.length)])} className="text-amber-700 font-semibold hover:underline">+ Add action</button>
          </div>
          <div className="space-y-2">
            {planSteps.map((step, i) => (
              <div
                key={step.id || i}
                className="space-y-1.5 p-2 bg-white border border-slate-200 rounded-md"
              >
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={step.title}
                    onChange={(e) => {
                      const next = [...planSteps];
                      next[i] = { ...next[i], title: e.target.value };
                      setPlanSteps(next);
                    }}
                    placeholder={`Action ${i + 1}`}
                    className="flex-1 px-3 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
                  />
                  <button
                    type="button"
                    onClick={() => setPlanSteps(planSteps.filter((_, idx) => idx !== i))}
                    className="px-2 text-slate-400 hover:text-red-600"
                  >
                    Remove
                  </button>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                  <select
                    value={step.owner}
                    onChange={(e) => {
                      const next = [...planSteps];
                      next[i] = { ...next[i], owner: e.target.value };
                      setPlanSteps(next);
                    }}
                    className="px-2 py-1 border border-slate-300 rounded"
                  >
                    <option value="teacher">Teacher</option>
                    <option value="student">Student</option>
                  </select>
                  <select
                    value={step.type}
                    onChange={(e) => {
                      const next = [...planSteps];
                      next[i] = { ...next[i], type: e.target.value };
                      setPlanSteps(next);
                    }}
                    className="px-2 py-1 border border-slate-300 rounded"
                  >
                    {ACTION_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {type.replace(/_/g, " ")}
                      </option>
                    ))}
                  </select>
                  <label className="flex items-center gap-1">
                    <span>Due</span>
                    <input
                      type="date"
                      value={step.due_date || ""}
                      onChange={(e) => {
                        const next = [...planSteps];
                        next[i] = { ...next[i], due_date: e.target.value };
                        setPlanSteps(next);
                      }}
                      className="px-2 py-1 border border-slate-300 rounded"
                    />
                  </label>
                  {step.metric_key && (
                    <span className="font-mono text-amber-700">
                      tracks {step.metric_key.replace(/_/g, " ")}
                    </span>
                  )}
                </div>
              </div>
            ))}
            {!planSteps.length && (
              <p className="text-[11px] text-slate-400">
                Add trackable actions, or leave empty to use the recommended plan.
              </p>
            )}
          </div>
        </div>

        <div>
          <label htmlFor="field-success-metric" className="block font-semibold text-slate-700 mb-1">Success metric</label>
          <input
            id="field-success-metric"
            type="text"
            value={successMetric}
            onChange={(e) => setSuccessMetric(e.target.value)}
            placeholder="e.g. Attendance reaches 85% within 4 weeks"
            className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500/50 shadow-2xs"
          />
        </div>

        <div className="pt-2">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={visibleToStudent}
              onChange={(e) => setVisibleToStudent(e.target.checked)}
              className="rounded border-slate-300 text-amber-600 focus:ring-amber-500"
            />
            <span className="text-slate-800 font-medium">
              Share plan goals with student on their dashboard
            </span>
          </label>
          <p className="text-[11px] text-slate-400 mt-1 pl-6">
            Detailed teacher follow-up notes always remain confidential.
          </p>
        </div>

        <div className="flex items-center justify-end gap-2 pt-4 border-t border-slate-200">
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            className="px-3.5 py-2 rounded-lg text-slate-600 hover:bg-slate-100 font-semibold"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white font-semibold rounded-lg shadow-xs cursor-pointer disabled:opacity-50"
          >
            {submitting ? "Saving…" : "Save plan"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
