import { Route, Routes } from "react-router";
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

export default function App() {
  return (
    <Routes>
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
