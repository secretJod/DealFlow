import { lazy, Suspense } from "react";
import { Routes, Route } from "react-router-dom";
import { ThemeProvider } from "./context/ThemeContext";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./components/ui";
import Navbar from "./components/layout/Navbar";
import Footer from "./components/layout/Footer";
import PageLoader from "./components/layout/PageLoader";

// Route-level code splitting: each page is its own chunk.
const Home = lazy(() => import("./Home"));
const Login = lazy(() => import("./Login"));
const Register = lazy(() => import("./Register"));
const CreateListing = lazy(() => import("./CreateListing"));
const Profile = lazy(() => import("./Profile"));
const ChatRoom = lazy(() => import("./ChatRoom"));

function Shell() {
  // Legacy pages still take setToken; they're redesigned in the next PR.
  const { login, logout } = useAuth();
  const setToken = (t) => (t ? login(t) : logout());

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar onOpenAssistant={() => window.location.assign("/chat")} />
      <main id="main" className="flex-1">
        <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<Login setToken={setToken} />} />
            <Route path="/register" element={<Register />} />
            <Route path="/sell" element={<CreateListing />} />
            <Route path="/profile" element={<Profile setToken={setToken} />} />
            <Route path="/chat" element={<ChatRoom />} />
          </Routes>
        </Suspense>
      </main>
      <Footer />
    </div>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ToastProvider>
          <Shell />
        </ToastProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
