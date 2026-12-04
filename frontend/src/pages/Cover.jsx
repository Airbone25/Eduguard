import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  FileSpreadsheet,
  GraduationCap,
  HeartHandshake,
  ShieldCheck,
  SlidersHorizontal,
  TrendingDown,
  Users,
} from "lucide-react";
import { Brand } from "@/components/layout/AppLayout";
import { useAuth } from "@/features/auth/context";
import { roleHome, roleLabel } from "@/lib/utils";

const rolePerspectives = {
  teacher: {
    label: "Teacher workspace",
    heading: "See which students shifted, and why.",
    summary:
      "Record weekly classroom attendance, assessment scores, and assignment completion in one place. Review ranked student signals with exact mathematical factor attributions before deciding how to reach out.",
    capabilities: [
      "Log raw weekly observations or upload class CSV sheets",
      "Inspect per-student risk trajectories & 4-week Monte Carlo projections",
      "Test counterfactual changes with the What-If simulator (nothing saved)",
      "Convert recommendations into trackable action plans with due dates and follow-ups",
    ],
    boundaryTitle: "Teacher-facing aid only",
    boundaryNote:
      "Probabilities and factor attributions exist exclusively inside teacher and administrator views. A signal starts a conversation; it never replaces educator judgment.",
    destination: "/teacher/dashboard",
  },
  school_admin: {
    label: "School administrator",
    heading: "Keep school structure and rosters aligned.",
    summary:
      "Manage classrooms, subjects, course offerings, teachers, and student enrollments scoped strictly to your school tenant, with dry-run CSV validation before committing data.",
    capabilities: [
      "Create and maintain teachers, students, classes, and subject catalogs",
      "Assign faculty and manage active or withdrawn course enrollments",
      "Run two-step CSV dry-run validation with row-by-row error reports",
      "Configure school identity and review historical import jobs",
    ],
    boundaryTitle: "Composite tenant isolation",
    boundaryNote:
      "Every tenant-scoped record carries school identity in composite PostgreSQL foreign keys, preventing cross-school data access at the database layer.",
    destination: "/admin/dashboard",
  },
  student: {
    label: "Student learning space",
    heading: "Follow progress and shared goals without labels.",
    summary:
      "Students see their own attendance consistency, assessment curves, on-time streaks, and any support plans explicitly marked visible by their teacher—never risk scores.",
    capabilities: [
      "Review weekly score, attendance, and assignment trends over 4 weeks, 8 weeks, or a term",
      "Celebrate on-time assignment streaks and four-week improvements",
      "Track attendance and score targets on teacher-shared support plans",
      "Keep private teacher follow-up notes and internal risk classifications completely hidden",
    ],
    boundaryTitle: "Structural privacy rule",
    boundaryNote:
      "Student API schemas simply do not contain risk probabilities, severity tiers, or teacher-only notes. Privacy is enforced by contract, not just UI hiding.",
    destination: "/student/dashboard",
  },
};

const specimenFactors = [
  { label: "Attendance change (4 wk)", value: "-18 pts", impact: "+0.34", direction: "raises" },
  { label: "Late submissions", value: "3 this wk", impact: "+0.22", direction: "raises" },
  { label: "Assessment average", value: "58%", impact: "+0.17", direction: "raises" },
  { label: "Quiz attempts", value: "2 / 2", impact: "-0.09", direction: "lowers" },
];

export default function Cover() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [activeRole, setActiveRole] = useState("teacher");
  const [submitting, setSubmitting] = useState(false);
  const [demoError, setDemoError] = useState("");

  const perspective = rolePerspectives[activeRole];

  const handleExploreRole = async (email, password) => {
    setDemoError("");
    setSubmitting(true);
    try {
      const user = await auth.signIn({
        school_slug: "spring-days",
        email,
        password,
      });
      navigate(roleHome[user.role], { replace: true });
    } catch (err) {
      setDemoError(
        err?.message ||
          "Could not connect to Spring Days School. Ensure the backend API is running or sign in manually.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="cover-page">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      <header className="cover-header">
        <div className="cover-header-inner">
          <Link to="/" className="cover-brand-link" aria-label="EduGuard home">
            <Brand />
          </Link>

          <nav className="cover-nav" aria-label="Page sections">
            <a href="#workflow">How it works</a>
            <a href="#roles">Three roles</a>
            <a href="#architecture">System scope</a>
            <a href="#explore">Spring Days demo</a>
          </nav>

          <div className="cover-header-actions">
            {auth.user ? (
              <>
                <Link
                  to={roleHome[auth.user.role] || "/login"}
                  className="button button-primary"
                >
                  Open {roleLabel[auth.user.role]?.toLowerCase() || ""} workspace
                  <ArrowRight size={15} />
                </Link>
              </>
            ) : (
              <>
                <a href="#explore" className="button button-secondary cover-demo-jump">
                  Try demo
                </a>
                <Link to="/login" className="button button-primary">
                  Sign in
                  <ArrowRight size={15} />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        {/* Band 1: Editorial Hero Split */}
        <section className="cover-hero">
          <div className="cover-hero-copy">
            <p className="cover-eyebrow">
              Early-warning academic risk · Teacher-facing signal journal
            </p>
            <h1>
              Every student has a story.
              <br />
              <em>Stay close to it.</em>
            </h1>
            <p className="cover-lead">
              EduGuard connects raw weekly classroom observations to explained
              risk trajectories and trackable support plans — while keeping
              every underlying score strictly private from students.
            </p>

            <div className="cover-cta-row">
              {auth.user ? (
                <Link
                  to={roleHome[auth.user.role] || "/login"}
                  className="button button-primary"
                >
                  Continue to my workspace
                  <ArrowRight size={16} />
                </Link>
              ) : (
                <Link to="/login" className="button button-primary">
                  Sign in to your school
                  <ArrowRight size={16} />
                </Link>
              )}
              <a href="#workflow" className="button button-secondary">
                See how signals work
              </a>
            </div>

            <div className="cover-promise">
              <ShieldCheck size={17} />
              <span>
                Insights inform. Educators decide. Risk scores are never shown
                to students.
              </span>
            </div>
          </div>

          {/* Specimen Card matching Signal Panel & Evidence Content UI */}
          <aside
            className="cover-specimen"
            aria-label="Illustrative teacher signal card"
          >
            <div className="signal-panel">
              <div className="section-heading">
                <div>
                  <h2>
                    Sample signal slip <span className="count-label">1</span>
                  </h2>
                  <p>Illustrative teacher view · weekly-v1 model</p>
                </div>
                <span className="status-label tone-critical">
                  <TrendingDown size={14} />
                  Check in
                </span>
              </div>

              <div className="signal-row">
                <div className="signal-person">
                  <span className="student-avatar tone-critical">AK</span>
                  <div>
                    <span className="student-name">Aarav Kulkarni</span>
                    <p>Grade 10-A · Mathematics · Roll S014</p>
                  </div>
                </div>

                <p className="signal-observation">
                  Attendance fell 18 percentage points over four weeks alongside
                  three late homework submissions.
                </p>

                <details className="evidence-disclosure" open>
                  <summary>
                    What informed this signal <ChevronDown size={15} />
                  </summary>
                  <div className="evidence-content">
                    <div className="risk-comparison">
                      <strong>Exact logit contributions</strong>
                      <span className="cover-mono-tag">coef × z</span>
                    </div>

                    <ul className="cover-factor-list">
                      {specimenFactors.map((item) => (
                        <li key={item.label}>
                          <span>
                            {item.label}{" "}
                            <small className="cover-factor-observed">
                              ({item.value})
                            </small>
                          </span>
                          <strong
                            className={
                              item.direction === "raises"
                                ? "cover-impact-raises"
                                : "cover-impact-lowers"
                            }
                          >
                            {item.impact}
                          </strong>
                        </li>
                      ))}
                    </ul>

                    <div className="cover-action-preview">
                      <CalendarDays size={15} />
                      <span>
                        <strong>Next step:</strong> Morning attendance check-in
                        · 2 of 3 actions pending
                      </span>
                    </div>

                    <small>
                      Illustrative specimen. Real data loads once signed in.
                    </small>
                  </div>
                </details>
              </div>

              <div className="signal-footnote">
                <ShieldCheck size={14} />
                <span>
                  Advisory only · Teacher eyes only · Never visible to students
                </span>
              </div>
            </div>
          </aside>
        </section>

        {/* Band 2: Plum Deep 3-Step Workflow */}
        <section id="workflow" className="cover-plum-band">
          <div className="cover-section-inner">
            <div className="cover-band-header">
              <p className="cover-eyebrow-dark">From classroom week to action</p>
              <h2>
                Raw school records in.
                <br />
                <em>Explainable support out.</em>
              </h2>
              <p>
                Teachers never enter derived ML features. One pure feature
                builder computes all 40 longitudinal metrics identically for
                model training and live inference.
              </p>
            </div>

            <ol className="cover-steps">
              <li>
                <div className="cover-step-head">
                  <span className="cover-step-num">01 · Notice</span>
                  <FileSpreadsheet size={18} />
                </div>
                <h3>Record a week of learning</h3>
                <p>
                  Enter classes held and attended, assessment scores, late
                  submissions, and study hours—or validate and import a weekly
                  CSV batch.
                </p>
              </li>

              <li>
                <div className="cover-step-head">
                  <span className="cover-step-num">02 · Understand</span>
                  <SlidersHorizontal size={18} />
                </div>
                <h3>Inspect the evidence &amp; simulate</h3>
                <p>
                  View exact logit contributions, a 4-week Monte Carlo forecast
                  band, and test hypothetical improvements in the What-If panel
                  without altering records.
                </p>
              </li>

              <li>
                <div className="cover-step-head">
                  <span className="cover-step-num">03 · Support</span>
                  <HeartHandshake size={18} />
                </div>
                <h3>Track plans, reminders &amp; goals</h3>
                <p>
                  Turn actionable blocks into structured plans with owners, due
                  dates, overdue reminders, live goal checks, and an immutable
                  follow-up timeline.
                </p>
              </li>
            </ol>
          </div>
        </section>

        {/* Band 3: Role-Separated Workspaces & Privacy Ledger */}
        <section id="roles" className="cover-section">
          <div className="cover-section-inner">
            <div className="section-heading class-heading">
              <div>
                <h2>Built for three distinct school roles</h2>
                <p>
                  Each person sees only what serves their role—and students are
                  shielded from risk labels by schema contract.
                </p>
              </div>
            </div>

            <div className="overview-grid">
              <div className="signal-panel">
                <div
                  className="filter-tabs"
                  role="tablist"
                  aria-label="Preview school roles"
                >
                  {Object.entries(rolePerspectives).map(([key, item]) => (
                    <button
                      key={key}
                      type="button"
                      role="tab"
                      aria-selected={activeRole === key}
                      aria-pressed={activeRole === key}
                      onClick={() => setActiveRole(key)}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>

                <div className="cover-role-body">
                  <h3>{perspective.heading}</h3>
                  <p className="cover-role-summary">{perspective.summary}</p>

                  <ul className="cover-check-list">
                    {perspective.capabilities.map((cap) => (
                      <li key={cap}>
                        <Check size={15} />
                        <span>{cap}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="signal-footnote">
                  <ShieldCheck size={14} />
                  <span>
                    <strong>{perspective.boundaryTitle}:</strong>{" "}
                    {perspective.boundaryNote}
                  </span>
                </div>
              </div>

              <aside className="overview-aside">
                <section className="weekly-note">
                  <ShieldCheck size={24} strokeWidth={1.5} />
                  <h2>
                    Aid,
                    <br />
                    not verdict.
                  </h2>
                  <p>
                    Student API schemas contain zero risk probability, severity,
                    or private note fields. Multi-tenant isolation is enforced
                    with composite PostgreSQL foreign keys.
                  </p>
                  <Link to="/login" className="text-link">
                    Sign in to workspace <ArrowRight size={16} />
                  </Link>
                </section>

                <p className="quiet-note">
                  <BookOpen size={18} />
                  Checksum-verified scikit-learn 1.6.1 loading refuses tampered
                  or mismatched model artifacts before serving scores.
                </p>
              </aside>
            </div>
          </div>
        </section>

        {/* Band 4: Grounded Technical Specifications & Honest Limits */}
        <section id="architecture" className="cover-section cover-section-ruled">
          <div className="cover-section-inner">
            <div className="section-heading class-heading">
              <div>
                <h2>System architecture &amp; honest boundaries</h2>
                <p>
                  FastAPI + PostgreSQL + scikit-learn 1.6.1 + React 19, documented
                  plainly without overstated claims.
                </p>
              </div>
            </div>

            <div className="metric-strip cover-specs-strip">
              <div className="metric-item">
                <div className="metric-label">Temporal features</div>
                <div className="metric-value">40</div>
                <div className="metric-detail">
                  Shared train/serve feature builder (weekly-v1)
                </div>
              </div>
              <div className="metric-item">
                <div className="metric-label">Model pipeline</div>
                <div className="metric-value">LR</div>
                <div className="metric-detail">
                  Median imputer, scaler &amp; exact logit weights
                </div>
              </div>
              <div className="metric-item">
                <div className="metric-label">Forecast horizon</div>
                <div className="metric-value">4 wks</div>
                <div className="metric-detail">
                  Seeded Monte Carlo paths with confidence band
                </div>
              </div>
              <div className="metric-item">
                <div className="metric-label">Student risk leaks</div>
                <div className="metric-value">0</div>
                <div className="metric-detail">
                  Omitted structurally from student response schemas
                </div>
              </div>
              <div className="metric-item">
                <div className="metric-label">Role workspaces</div>
                <div className="metric-value">3</div>
                <div className="metric-detail">
                  Teacher, school administrator &amp; student views
                </div>
              </div>
            </div>

            <div className="cover-honesty-note">
              <strong>Validity note:</strong> The bundled risk model is trained on
              synthetic longitudinal student records (800–1,600 synthetic
              students across 14 weeks) to demonstrate pipeline fidelity,
              explainability, and intervention workflows. It has not been
              evaluated on real school outcomes and should never be treated as a
              clinical or academic diagnosis.
            </div>
          </div>
        </section>

        {/* Band 5: Explore Spring Days School */}
        <section id="explore" className="cover-section cover-explore">
          <div className="cover-section-inner cover-explore-card">
            <div className="cover-explore-copy">
              <p className="cover-eyebrow">Seeded evaluation workspace</p>
              <h2>Explore Spring Days School</h2>
              <p>
                Jump directly into a seeded 120-student school with eight weeks
                of observations, saved predictions, recommended action blocks,
                and active support plans.
              </p>
              {demoError && (
                <p role="alert" className="form-error">
                  {demoError}
                </p>
              )}
            </div>

            <div className="cover-explore-actions">
              <div className="cover-role-buttons">
                {[
                  [
                    "teacher",
                    "Teacher",
                    "Maya Sharma",
                    BookOpen,
                    "teacher1@springdays.edu",
                    "teacher123",
                  ],
                  [
                    "admin",
                    "Administrator",
                    "Spring Admin",
                    Users,
                    "admin@springdays.edu",
                    "admin123",
                  ],
                  [
                    "student",
                    "Student",
                    "Roll S001",
                    GraduationCap,
                    "student001@springdays.edu",
                    "student123",
                  ],
                ].map(([id, label, subtitle, Icon, email, password]) => (
                  <button
                    key={id}
                    type="button"
                    className="demo-role cover-demo-role"
                    disabled={submitting}
                    onClick={() => handleExploreRole(email, password)}
                  >
                    <Icon size={19} strokeWidth={1.6} />
                    <span className="cover-demo-role-text">
                      <strong>{label}</strong>
                      <small>{subtitle}</small>
                    </span>
                    <ArrowRight size={15} />
                  </button>
                ))}
              </div>

              <div className="cover-explore-links">
                <Link to="/login" className="text-link">
                  Sign in with another school code <ArrowRight size={14} />
                </Link>
                <span>School slug: spring-days · Real database persistence</span>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="app-footer cover-footer">
        <span>EduGuard · Student support, thoughtfully connected.</span>
        <span>Signals guide a conversation. They are not a diagnosis.</span>
      </footer>
    </div>
  );
}

