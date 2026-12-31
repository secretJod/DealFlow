import { lazy, Suspense, useEffect } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { ThemeProvider } from "./context/ThemeContext";
import { AuthProvider } from "./context/AuthContext";
import { AssistantProvider, useAssistant } from "./context/AssistantContext";
import AssistantLauncher from "./components/chat/AssistantLauncher";
import { ToastProvider } from "./components/ui";
import Navbar from "./components/layout/Navbar";
import Footer from "./components/layout/Footer";
import PageLoader from "./components/layout/PageLoader";
import RequireAuth from "./components/RequireAuth";
// Home is the main landing page: bundled eagerly to skip a round trip (LCP).
import Home from "./pages/Home";

// Route-level code splitting: each page is its own chunk.
const ListingDetail = lazy(() => import("./pages/ListingDetail"));
const ListingForm = lazy(() => import("./pages/ListingForm"));
const SellStart = lazy(() => import("./pages/SellStart"));
const BuyChat = lazy(() => import("./pages/BuyChat"));
const Profile = lazy(() => import("./pages/Profile"));
const HowItWorks = lazy(() => import("./pages/HowItWorks"));
const NotFound = lazy(() => import("./pages/NotFound"));

/** Old /chat links open the assistant panel over the home page. */
function ChatRedirect() {
  const { openAssistant } = useAssistant();
  useEffect(() => openAssistant(), [openAssistant]);
  return <Navigate to="/" replace />;
}

function Shell() {
  const { openAssistant } = useAssistant();
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar onOpenAssistant={() => openAssistant()} />
      <main id="main" className="min-h-[calc(100vh-4rem)] flex-1">
        <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/listings/:id" element={<ListingDetail />} />
            <Route path="/listings/:id/edit" element={<RequireAuth><ListingForm /></RequireAuth>} />
            <Route path="/sell" element={<RequireAuth><SellStart /></RequireAuth>} />
            <Route path="/sell/form" element={<RequireAuth><ListingForm /></RequireAuth>} />
            <Route path="/buy" element={<RequireAuth><BuyChat /></RequireAuth>} />
            <Route path="/profile" element={<RequireAuth><Profile /></RequireAuth>} />
            <Route path="/how-it-works" element={<HowItWorks />} />
            <Route path="/chat" element={<ChatRedirect />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </main>
      <Footer />
      <AssistantLauncher />
    </div>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ToastProvider>
          <AssistantProvider>
            <Shell />
          </AssistantProvider>
        </ToastProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
