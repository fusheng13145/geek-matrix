import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/AppLayout";
import Dashboard from "./pages/Dashboard";
import Parsing from "./pages/Parsing";
import Knowledge from "./pages/Knowledge";
import Todos from "./pages/Todos";
import Schedule from "./pages/Schedule";
import Projects from "./pages/Projects";
import StatsPage from "./pages/StatsPage";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/parsing" element={<Parsing />} />
          <Route path="/knowledge" element={<Knowledge />} />
          <Route path="/todos" element={<Todos />} />
          <Route path="/schedule" element={<Schedule />} />
          <Route path="/projects" element={<Projects />} />
          <Route path="/stats" element={<StatsPage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
