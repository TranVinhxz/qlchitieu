import { Spin } from "antd";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { AlertsProvider } from "@/context/AlertsContext";
import MainLayout from "@/layouts/MainLayout";
import LoginPage from "@/pages/LoginPage";
import RegisterPage from "@/pages/RegisterPage";
import DashboardPage from "@/pages/DashboardPage";
import TransactionsPage from "@/pages/TransactionsPage";
import BudgetsPage from "@/pages/BudgetsPage";
import ReportsPage from "@/pages/ReportsPage";
import SavingsGoalsPage from "@/pages/SavingsGoalsPage";
import AlertsPage from "@/pages/AlertsPage";
import ChatbotPage from "@/pages/ChatbotPage";
import MealPlansPage from "@/pages/MealPlansPage";
import FoodsPage from "@/pages/FoodsPage";
import ShoppingListsPage from "@/pages/ShoppingListsPage";
import ReceiptsPage from "@/pages/ReceiptsPage";
import SettingsPage from "@/pages/SettingsPage";

function ProtectedLayout() {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Spin size="large" tip="Đang tải..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return (
    <AlertsProvider>
      <MainLayout />
    </AlertsProvider>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedLayout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/transactions" element={<TransactionsPage />} />
        <Route path="/wallets" element={<BudgetsPage />} />
        <Route path="/budgets" element={<BudgetsPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/savings-goals" element={<SavingsGoalsPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/chat" element={<ChatbotPage />} />
        <Route path="/meal-plans" element={<MealPlansPage />} />
        <Route path="/foods" element={<FoodsPage />} />
        <Route path="/shopping-lists" element={<ShoppingListsPage />} />
        <Route path="/receipts" element={<ReceiptsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );
}
