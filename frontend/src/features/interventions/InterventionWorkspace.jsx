import React, { useState, useEffect } from "react";
import { Plus, Sparkles } from "lucide-react";
import { interventionApi } from "@/lib/api/interventions";
import { InterventionCard } from "./InterventionCard";
import { InterventionEditor } from "./InterventionEditor";
import { LoadingSkeleton, EmptyState } from "@/components/common/states";

export function InterventionWorkspace({
  studentId,
  courseId,
  prediction,
  progress,
}) {
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeRecommendation, setActiveRecommendation] = useState(null);

  const fetchPlans = async () => {
    try {
      const data = await interventionApi.list(studentId, courseId);
      setPlans(data || []);
    } catch (err) {
      console.error("Failed to load plans:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPlans();
  }, [studentId, courseId]);

  const recKey = (rec) => rec.template_id || `${rec.source}:${rec.name}`;

  return (
    <div className="space-y-6">
      {prediction?.recommendations?.length ? (
        <section className="bg-amber-500/5 border border-amber-500/20 rounded-xl p-5 shadow-xs">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles size={16} className="text-amber-600" />
            <h3 className="text-xs font-bold  text-amber-950">
              Suggested next steps
            </h3>
          </div>
          <p className="text-xs text-slate-600 mb-4">
            Built from this student's measured signals. Each plan is a set of trackable actions with owners, due dates, and goal checks.
          </p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {prediction.recommendations.map((rec) => (
              <div
                key={recKey(rec)}
                className="p-4 bg-white border border-amber-200/80 rounded-lg flex flex-col justify-between shadow-2xs hover:shadow-xs transition-shadow"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="text-xs font-bold text-slate-900 mb-1">
                      {rec.name}
                    </h4>
                    <div className="flex items-center gap-1 shrink-0">
                      <span className="font-mono text-[10px] font-bold text-slate-700 bg-slate-100 border border-slate-200 px-1.5 py-0.5 rounded">
                        {rec.source === "dynamic_rules" ? "action plan" : "template"}
                      </span>
                      <span className="font-mono text-[10px] font-bold text-amber-800 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded">
                        {typeof rec.match_score === "number" ? rec.match_score.toFixed(2) : "—"}
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed mb-2">
                    {rec.reason}
                  </p>
                  {!!rec.breakdown?.length && (
                    <div className="flex flex-wrap gap-1 mb-2">
                      {rec.breakdown.map((item) => (
                        <span
                          key={`${item.factor}-${item.signal}`}
                          className="font-mono text-[10px] text-slate-600 bg-slate-50 border border-slate-200 px-1.5 py-0.5 rounded"
                          title={`${item.signal}: severity ${item.severity} × weight ${item.weight}`}
                        >
                          {item.factor.replace(/_/g, " ")} +{item.contribution?.toFixed?.(2) ?? item.contribution}
                        </span>
                      ))}
                    </div>
                  )}
                  {!!(rec.actions?.length || rec.steps?.length) && (
                    <ol className="list-decimal list-inside space-y-0.5 mb-2 text-[11px] text-slate-600">
                      {(rec.actions?.length
                        ? rec.actions.map((action) => action.title)
                        : rec.steps
                      ).map((step, index) => (
                        <li key={index}>{step}</li>
                      ))}
                    </ol>
                  )}
                  {rec.success_metric && (
                    <p className="text-[11px] font-medium text-emerald-800 mb-3">
                      Success: {rec.success_metric}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setActiveRecommendation(rec)}
                  className="self-start px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold rounded-md shadow-2xs transition-colors cursor-pointer"
                >
                  Use this plan
                </button>
              </div>
            ))}
          </div>
        </section>
      ) : prediction ? (
        <section className="bg-slate-50 border border-slate-200 rounded-xl p-5 shadow-xs">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles size={16} className="text-slate-400" />
            <h3 className="text-xs font-bold text-slate-800">Suggested next steps</h3>
          </div>
          <p className="text-xs text-slate-600">
            No action plan clears the evidence threshold for this assessment. Review the
            measured signals and create a plan manually if support is still needed.
          </p>
        </section>
      ) : null}

      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-bold text-slate-900">Support plans</h3>
          <p className="text-xs text-slate-500">
            Structured intervention timeline and goal tracking for this course.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setActiveRecommendation({ template_id: "", source: "manual" })}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg shadow-xs cursor-pointer transition-colors"
        >
          <Plus size={14} />
          <span>Create a plan</span>
        </button>
      </div>

      {loading ? (
        <LoadingSkeleton label="Loading support plans…" />
      ) : plans.length ? (
        <div className="space-y-4">
          {plans.map((plan) => (
            <InterventionCard
              key={plan.id}
              plan={plan}
              progress={progress}
              onRefresh={fetchPlans}
            />
          ))}
        </div>
      ) : (
        <EmptyState
          title="No support plans created yet"
          description="Use a suggested plan above or create a custom plan."
        />
      )}

      {activeRecommendation !== null && (
        <InterventionEditor
          studentId={studentId}
          courseId={courseId}
          prediction={prediction}
          recommendation={activeRecommendation}
          templateId={activeRecommendation.template_id || ""}
          onClose={() => setActiveRecommendation(null)}
          onSaved={fetchPlans}
        />
      )}
    </div>
  );
}
