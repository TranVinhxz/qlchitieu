import { api } from "./http";
import type {
  AIAction,
  AiStatus,
  Alert,
  AlertList,
  Budget,
  BudgetCompare,
  Category,
  ChatReply,
  Conversation,
  DashboardData,
  FoodBudgetState,
  FoodProduct,
  MealPlan,
  Persona,
  Receipt,
  ReceiptScan,
  Recipe,
  ReportOverview,
  SavingsGoal,
  ServiceStatus,
  ShoppingList,
  Transaction,
  TransactionList,
  Transfer,
  User,
  UserSettings,
  Wallet,
  WalletType,
} from "@/types";

// ---------------- Auth & người dùng ----------------
export const authApi = {
  login: (email: string, password: string) =>
    api.post<{ access_token: string; expires_in: number }>("/api/auth/login", { email, password }),
  register: (full_name: string, email: string, password: string) =>
    api.post<{ access_token: string }>("/api/auth/register", { full_name, email, password }),
  logout: () => api.post("/api/auth/logout"),
  me: () => api.get<User>("/api/auth/me"),
};

export const userApi = {
  updateProfile: (data: { full_name?: string; avatar_url?: string }) => api.put<User>("/api/users/me", data),
  uploadAvatar: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post<User>("/api/users/me/avatar", form, { headers: { "Content-Type": "multipart/form-data" } });
  },
  changePassword: (current_password: string, new_password: string) =>
    api.post("/api/users/me/password", { current_password, new_password }),
  getSettings: () => api.get<UserSettings>("/api/users/me/settings"),
  updateSettings: (data: Partial<UserSettings>) => api.put<UserSettings>("/api/users/me/settings", data),
};

export const categoryApi = {
  list: (type?: "income" | "expense") => api.get<Category[]>("/api/categories", { params: type ? { type } : {} }),
  create: (data: { name: string; type: "income" | "expense"; icon?: string; color?: string }) =>
    api.post<Category>("/api/categories", data),
  update: (id: string, data: { name?: string; icon?: string; color?: string }) =>
    api.put<Category>(`/api/categories/${id}`, data),
  remove: (id: string) => api.delete(`/api/categories/${id}`),
};

// ---------------- Giao dịch ----------------
export interface TransactionQuery {
  search?: string;
  type?: "income" | "expense";
  category_id?: string;
  wallet_id?: string;
  start_date?: string;
  end_date?: string;
  min_amount?: number;
  max_amount?: number;
  page?: number;
  page_size?: number;
  sort?: "date_desc" | "date_asc" | "amount_desc" | "amount_asc";
}

export const transactionApi = {
  list: (params: TransactionQuery) => api.get<TransactionList>("/api/transactions", { params }),
  create: (data: {
    name: string;
    amount: number;
    type: "income" | "expense";
    category_id: string;
    transaction_date: string;
    note?: string;
    wallet_id?: string | null;
  }) => api.post<Transaction>("/api/transactions", data),
  update: (id: string, data: Partial<Transaction>) => api.put<Transaction>(`/api/transactions/${id}`, data),
  remove: (id: string) => api.delete(`/api/transactions/${id}`),
};

// ---------------- Ngân sách ----------------
export const budgetApi = {
  list: (month?: string) => api.get<Budget[]>("/api/budgets", { params: month ? { month } : {} }),
  foodBudget: () => api.get<FoodBudgetState>("/api/budgets/food-budget"),
  create: (data: { category_id: string | null; month: string; amount: number; period_type?: string; start_date?: string | null; end_date?: string | null }) =>
    api.post<Budget>("/api/budgets", data),
  update: (id: string, data: { amount?: number; category_id?: string | null }) =>
    api.put<Budget>(`/api/budgets/${id}`, data),
  remove: (id: string) => api.delete(`/api/budgets/${id}`),
  compare: (month: string, months = 3) =>
    api.get<BudgetCompare[]>("/api/budgets/compare/months", { params: { month, months } }),
};

// ---------------- Ví & chuyển ví (multi-wallet) ----------------
export const walletApi = {
  list: (includeArchived = true) => api.get<Wallet[]>("/api/wallets", { params: { include_archived: includeArchived } }),
  get: (id: string) => api.get<Wallet>(`/api/wallets/${id}`),
  create: (data: { name: string; wallet_type: WalletType; initial_balance?: number }) =>
    api.post<Wallet>("/api/wallets", data),
  patch: (id: string, data: { name?: string; wallet_type?: WalletType; initial_balance?: number; is_active?: boolean }) =>
    api.patch<Wallet>(`/api/wallets/${id}`, data),
  remove: (id: string) => api.delete(`/api/wallets/${id}`),
  summary: () =>
    api.get<{ total_assets: number; wallet_count: number; by_type: Record<string, number>; wallets: Wallet[] }>("/api/wallets/summary"),
};

export const transferApi = {
  list: (walletId?: string, limit = 50) => api.get<Transfer[]>("/api/transfers", { params: { wallet_id: walletId, limit } }),
  create: (data: { source_wallet_id: string; destination_wallet_id: string; amount: number; transfer_date: string; note?: string }) =>
    api.post<Transfer>("/api/transfers", data),
  reverse: (id: string) => api.post<Transfer>(`/api/transfers/${id}/reverse`),
};

// ---------------- Dashboard, báo cáo, mục tiêu, cảnh báo ----------------
export const dashboardApi = {
  get: (month?: string) => api.get<DashboardData>("/api/dashboard", { params: month ? { month } : {} }),
};

export const reportApi = {
  overview: (start_date: string, end_date: string) =>
    api.get<ReportOverview>("/api/reports/overview", { params: { start_date, end_date } }),
};

export const goalApi = {
  list: () => api.get<SavingsGoal[]>("/api/savings-goals"),
  create: (data: { name: string; target_amount: number; current_amount: number; deadline?: string | null; note?: string }) =>
    api.post<SavingsGoal>("/api/savings-goals", data),
  update: (id: string, data: Partial<{ name: string; target_amount: number; current_amount: number; deadline: string | null; note: string }>) =>
    api.put<SavingsGoal>(`/api/savings-goals/${id}`, data),
  remove: (id: string) => api.delete(`/api/savings-goals/${id}`),
  contribute: (id: string, amount: number, wallet_id?: string | null, note?: string) =>
    api.post<SavingsGoal>(`/api/savings-goals/${id}/contribute`, { amount, wallet_id: wallet_id || null, note: note || "" }),
  withdraw: (id: string, amount: number, wallet_id?: string | null, note?: string) =>
    api.post<SavingsGoal>(`/api/savings-goals/${id}/withdraw`, { amount, wallet_id: wallet_id || null, note: note || "" }),
  plan: (id: string) =>
    api.post<{
      goal_id: string;
      goal_name: string;
      plan: string;
      ai_available: boolean;
      target_amount: number;
      current_amount: number;
      remaining: number;
      monthly_required: number | null;
      months_left: number | null;
    }>(`/api/savings-goals/${id}/plan`),
};

export const alertApi = {
  list: (onlyUnread = false) => api.get<AlertList>("/api/alerts", { params: { only_unread: onlyUnread } }),
  markRead: (id: string) => api.post<Alert>(`/api/alerts/${id}/read`),
  markAllRead: () => api.post("/api/alerts/read-all"),
  remove: (id: string) => api.delete(`/api/alerts/${id}`),
};

// ---------------- AI chatbot & RAG ----------------
export const aiApi = {
  status: () => api.get<AiStatus>("/api/ai/status"),
  personas: () => api.get<{ id: Persona; label: string; description: string }[]>("/api/ai/personas"),
  conversations: () => api.get<Conversation[]>("/api/ai/conversations"),
  getConversation: (id: string) => api.get<Conversation>(`/api/ai/conversations/${id}`),
  createConversation: () => api.post<Conversation>("/api/ai/conversations"),
  deleteConversation: (id: string) => api.delete(`/api/ai/conversations/${id}`),
  chat: (message: string, conversation_id?: string | null) =>
    api.post<ChatReply>("/api/ai/chat", { message, conversation_id: conversation_id || null }),
  confirmAction: (actionId: string) => api.post<AIAction>(`/api/ai/actions/${actionId}/confirm`),
  cancelAction: (actionId: string) => api.post<AIAction>(`/api/ai/actions/${actionId}/cancel`),
  reindex: () => api.post<{ indexed: number; backend: string }>("/api/ai/rag/reindex"),
  ragSearch: (query: string, limit = 5) =>
    api.post<{ backend: string; results: { text: string; kind?: string; name?: string; score: number }[] }>(
      "/api/ai/rag/search",
      null,
      { params: { query, limit } }
    ),
};

// ---------------- Thực phẩm & món ăn ----------------
export const foodApi = {
  list: (params?: { search?: string; category?: string }) => api.get<FoodProduct[]>("/api/food-products", { params }),
  categories: () => api.get<{ categories: string[] }>("/api/food-products/categories"),
  create: (data: {
    name: string;
    unit: string;
    category: string;
    calories?: number | null;
    protein?: number | null;
    fat?: number | null;
    carbs?: number | null;
    description?: string;
    price?: number | null;
    price_source?: string;
  }) => api.post<FoodProduct>("/api/food-products", data),
  update: (id: string, data: Partial<FoodProduct>) => api.put<FoodProduct>(`/api/food-products/${id}`, data),
  remove: (id: string) => api.delete(`/api/food-products/${id}`),
  prices: (id: string) => api.get<{ id: string; price: number; source: string; is_estimated: boolean; updated_at: string }[]>(`/api/food-products/${id}/prices`),
  addPrice: (id: string, data: { price: number; source: string; is_estimated?: boolean; source_url?: string }) =>
    api.post(`/api/food-products/${id}/prices`, data),
  importCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post<{ created: number; updated: number; prices_added: number; error_count: number; errors: { line: number; error: string }[] }>(
      "/api/food-products/import-csv",
      form,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
  },
};

export const recipeApi = {
  list: (params?: { search?: string; meal_type?: string; max_cook_minutes?: number }) =>
    api.get<Recipe[]>("/api/recipes", { params }),
  get: (id: string) => api.get<Recipe>(`/api/recipes/${id}`),
  create: (data: {
    name: string;
    description: string;
    image_url: string;
    meal_type: string;
    cook_minutes: number;
    servings: number;
    instructions: string[];
    calories?: number | null;
    tags: string[];
    ingredients: { product_id?: string | null; name: string; quantity: number; unit: string }[];
  }) => api.post<Recipe>("/api/recipes", data),
  update: (id: string, data: Partial<Recipe>) => api.put<Recipe>(`/api/recipes/${id}`, data),
  remove: (id: string) => api.delete(`/api/recipes/${id}`),
};

// ---------------- Thực đơn & đi chợ ----------------
export interface MealPlanGeneratePayload {
  start_date?: string;
  days: 1 | 3 | 7;
  people_count: number;
  daily_budget?: number | null;
  total_budget?: number | null;
  use_food_budget?: boolean;
  available_ingredients?: string[];
  preferred_foods?: string[];
  disliked_foods?: string[];
  max_cook_minutes?: number;
  goal?: string;
  title?: string;
  use_ai?: boolean;
  meal_types?: ("breakfast" | "lunch" | "dinner")[];
}

export const mealApi = {
  list: () => api.get<MealPlan[]>("/api/ai/meal-plans"),
  generate: (data: MealPlanGeneratePayload) => api.post<MealPlan>("/api/ai/meal-plans/generate", data),
  get: (id: string) => api.get<MealPlan>(`/api/ai/meal-plans/${id}`),
  remove: (id: string) => api.delete(`/api/ai/meal-plans/${id}`),
  makeShoppingList: (id: string) => api.post<ShoppingList>(`/api/ai/meal-plans/${id}/shopping-list`),
  swapItem: (planId: string, itemId: string, params: { recipe_id?: string; custom_name?: string }) =>
    api.put<MealPlan>(`/api/ai/meal-plans/${planId}/items/${itemId}`, null, { params }),
};

export const shoppingApi = {
  list: () => api.get<ShoppingList[]>("/api/shopping-lists"),
  get: (id: string) => api.get<ShoppingList>(`/api/shopping-lists/${id}`),
  create: (title: string) => api.post<ShoppingList>("/api/shopping-lists", { title }),
  remove: (id: string) => api.delete(`/api/shopping-lists/${id}`),
  addItem: (listId: string, data: { name: string; quantity: number; unit: string; estimated_price?: number; product_id?: string | null }) =>
    api.post<ShoppingList>(`/api/shopping-lists/${listId}/items`, data),
  updateItem: (listId: string, itemId: string, data: { quantity?: number; estimated_price?: number; is_checked?: boolean; note?: string }) =>
    api.put<ShoppingList>(`/api/shopping-lists/${listId}/items/${itemId}`, data),
  removeItem: (listId: string, itemId: string) =>
    api.delete<ShoppingList>(`/api/shopping-lists/${listId}/items/${itemId}`),
};

// ---------------- Hóa đơn OCR ----------------
export const receiptApi = {
  scan: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post<ReceiptScan>("/api/receipts/scan", form, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 600_000,
    });
  },
  list: (status?: string) => api.get<Receipt[]>("/api/receipts", { params: status ? { status } : {} }),
  get: (id: string) => api.get<Receipt>(`/api/receipts/${id}`),
  update: (id: string, data: {
    store_name?: string;
    purchase_date?: string;
    total_amount?: number;
    items?: { name: string; quantity: number; unit: string; unit_price: number; total_price?: number }[];
  }) => api.put<Receipt>(`/api/receipts/${id}`, data),
  confirm: (id: string, data: {
    store_name: string;
    purchase_date: string;
    category_id: string;
    total_amount: number;
    items: { name: string; quantity: number; unit: string; unit_price: number; total_price?: number }[];
    note?: string;
  }) => api.post<Receipt>(`/api/receipts/${id}/confirm`, data),
  discard: (id: string) => api.post<Receipt>(`/api/receipts/${id}/discard`),
};

export const systemApi = {
  services: () => api.get<ServiceStatus>("/api/health/services"),
};
