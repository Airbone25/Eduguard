# Functional Intervention Actions (replacing rigid templates)

## Goal

Turn support plans from static text (`plan_steps: list[str]`) into **functional,
trackable actions** with owners, due dates, cadence, completion evidence, live
goal evaluation, and automatic reminders. Action blocks replace the template
catalog as the plan-generation source.

The implementation stays **JSON-only**: structured actions live in the existing
`interventions.plan_steps` JSONB column, so no database migration is required.

## Why the current design is weak

- `intervention_templates` (backend/app/models/prediction.py) are just
  `tags` (factor -> weight) plus `steps: list[str]` and a text success metric.
- Recommendations are deterministic: `severity x template tag weight`
  (backend/app/services/recommendation_service.py).
- Once applied, steps become plain strings on the intervention. Nothing is
  trackable, evaluated, or acted on.
- There are no reminders, no per-action progress, and goal targets are only
  displayed against raw progress.

## Design

### ActionItem (stored in `plan_steps` JSONB)

```json
{
  "id": "a1",
  "block": "attendance",
  "type": "check_in|contact|practice|meeting|reminder|review|custom",
  "title": "Start a twice-weekly attendance check-in",
  "owner": "teacher|student",
  "status": "pending|in_progress|done|skipped",
  "due_date": "2026-12-08",
  "cadence": "once|daily|weekly|biweekly",
  "metric_key": "attendance_target|assessment_avg_score_target|null",
  "offset_days": 0,
  "evidence": null,
  "completed_at": null,
  "completed_by": null,
  "source": "block:attendance"
}
```

Legacy `list[str]` rows are normalized to `ActionItem` on read and on create.
No migration; the column already accepts JSON objects.

### Action blocks

`backend/app/services/action_plan_service.py` becomes the single plan generator.
Each `Block` gains action metadata (`action_type`, `owner`, `metric_key`,
`due_offsets`, `cadence`) and emits structured `actions` in addition to the
backward-compatible `steps` titles. Templates stop driving recommendations; the
template table/API remains available for explicit manual selection but is
deprecated as a recommendation source.

### Backend services

- `create_intervention` builds/normalizes actions from, in order:
  `data.plan_steps` -> recommendation `actions` -> recommendation `steps`
  -> template `steps` -> manual title. Due dates derive from `start_date +
  offset_days`.
- New action lifecycle helpers: complete, update (status/owner/due/cadence/
  evidence), and append a timeline `note` update. No new update-kind enum, so
  the DB check constraint is untouched.
- `evaluate_intervention` compares `goal_definition` targets against live
  `progress_for_student` values and returns per-goal `{target, current, met,
  at_risk}` plus overall `goals_met`.
- `action_summary` returns total/done/pending/skipped/overdue counts.
- Reminder aggregation returns overdue actions, passed review dates, and
  at-risk goals for a teacher's courses.
- Weekly record saves evaluate open interventions for the affected
  student/course and append one deduplicated timeline note when a goal newly
  becomes met or at risk.

### API (same `/teacher` router)

- `PATCH /interventions/{id}/actions/{action_id}`
- `POST /interventions/{id}/actions/{action_id}/complete`
- `POST /interventions/{id}/evaluate`
- `GET /intervention-reminders`
- Detail/list responses include `plan_steps` as action objects,
  `action_summary`, and (detail) `goal_evaluation`.

### Frontend

- `InterventionEditor`: editable action list (title, type, owner, due date,
  cadence, metric link) prefilled from `recommendation.actions`.
- `InterventionCard`: action checklist with completion, evidence, overdue
  styling, and a done/total progress bar.
- `InterventionWorkspace`: recommendation cards preview actions.
- Reminders panel on the teacher interventions page fed by
  `/teacher/intervention-reminders`.

## Phases

1. Backend: action blocks, `ActionItem` schemas, recommendation refactor.
2. Backend: intervention action lifecycle + goal evaluation + reminders + API.
3. Backend: weekly-record evaluation trigger.
4. Frontend: editor, checklist, workspace, reminders.
5. Tests, seed data, docs.
6. Lint/typecheck/tests.
7. Periodic commits delegated to a subagent.

## Compatibility / risks

- Legacy string steps are normalized, not dropped.
- Template admin endpoints stay valid for explicit selection; recommendation
  generation no longer reads them.
- No push/email delivery exists in the repo; reminders are computed in-app
  (feed/badges/timeline notes).
- Goal auto-completion is intentionally not automatic: the system flags
  "goal met" and leaves completion to the teacher.
