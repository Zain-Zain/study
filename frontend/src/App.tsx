import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, useSearchParams } from "react-router";
import { ErrorNotice } from "./components/ui/ErrorNotice";
import { Spinner } from "./components/ui/Spinner";
import LoginPage from "./pages/LoginPage";
import SignupPage from "./pages/SignupPage";
import { setUnauthorizedHandler } from "./services/api";
import { ME_KEY, safeNext, useMe } from "./services/auth";
import { AppShell } from "./components/layout/AppShell";
import AssistantPage from "./pages/AssistantPage";
import DeckPage from "./pages/DeckPage";
import DashboardPage from "./pages/DashboardPage";
import LecturePage from "./pages/LecturePage";
import LibraryPage from "./pages/LibraryPage";
import NotFoundPage from "./pages/NotFoundPage";
import QuizPage from "./pages/QuizPage";
import QuizTakePage from "./pages/QuizTakePage";
import SettingsPage from "./pages/SettingsPage";
import StudyPage from "./pages/StudyPage";
import SubjectPage from "./pages/SubjectPage";
import UsagePage from "./pages/UsagePage";

// Logged-in visitors to /login or /signup (including right after submitting) go on to ?next.
function AfterLogin() {
  const [params] = useSearchParams();
  return <Navigate to={safeNext(params.get("next"))} replace />;
}

export default function App() {
  const me = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  useEffect(() => {
    setUnauthorizedHandler(() => {
      const next = pathname + search;
      qc.clear();
      qc.setQueryData(ME_KEY, null);
      navigate(`/login?next=${encodeURIComponent(next)}`);
    });
  }, [qc, navigate, pathname, search]);

  if (me.isPending) return <div className="p-6"><Spinner /></div>;
  if (me.isError) return <div className="mx-auto max-w-sm p-6"><ErrorNotice error={me.error} /></div>;
  if (me.data === null) {
    return (
      <Routes>
        <Route path="login" element={<LoginPage />} />
        <Route path="signup" element={<SignupPage />} />
        <Route path="*" element={<Navigate to={`/login?next=${encodeURIComponent(pathname + search)}`} replace />} />
      </Routes>
    );
  }
  return (
    <Routes>
      <Route path="login" element={<AfterLogin />} />
      <Route path="signup" element={<AfterLogin />} />
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="library/subjects/:subjectId" element={<SubjectPage />} />
        <Route path="library/lectures/:lectureId" element={<LecturePage />} />
        <Route path="library/decks/:deckId" element={<DeckPage />} />
        <Route path="study" element={<StudyPage />} />
        <Route path="quiz" element={<QuizPage />} />
        <Route path="quiz/:quizId" element={<QuizTakePage />} />
        <Route path="assistant/:conversationId?" element={<AssistantPage />} />
        <Route path="usage" element={<UsagePage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
