import { BrowserRouter, Route, Routes } from "react-router-dom";
import ApiKeyGate from "./components/ApiKeyGate";
import Layout from "./components/Layout";
import Overview from "./pages/Overview";
import Requests from "./pages/Requests";
import TryIt from "./pages/TryIt";
import Unmatched from "./pages/Unmatched";

export default function App() {
  return (
    <BrowserRouter>
      <ApiKeyGate>
        {(_who, signOut) => (
          <Routes>
            <Route element={<Layout onSignOut={signOut} />}>
              <Route index element={<Overview />} />
              <Route path="requests" element={<Requests />} />
              <Route path="unmatched" element={<Unmatched />} />
              <Route path="try" element={<TryIt />} />
            </Route>
          </Routes>
        )}
      </ApiKeyGate>
    </BrowserRouter>
  );
}
