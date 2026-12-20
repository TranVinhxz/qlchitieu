export type TxnType = "income" | "expense";
export type Persona = "gentle" | "direct" | "strict";
export type MealType = "breakfast" | "lunch" | "dinner" | "snack";

export type WalletType = "cash" | "bank" | "ewallet" | "savings" | "custom";

export interface Wallet {
  id: string;
  user_id: string;
  name: string;
  wallet_type: WalletType;
  initial_balance: number;
  balance: number;
  income_total: number;
  expense_total: number;
  transfer_in_total: number;
  transfer_out_total: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Transfer {
  id: string;
  user_id: string;
  source_wallet_id: string;
  source_wallet_name: string | null;
  destination_wallet_id: string;
  destination_wallet_name: string | null;
  amount: number;
  transfer_date: string;
  note: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface FoodBudgetState {
  month: string;
  category_id: string | null;
  has_budget: boolean;
  budget_id: string | null;
  amount: number;
  spent: number;
  remaining: number;
  days_left: number;
  remaining_per_day: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar_url?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface UserSettings {
  monthly_income: number;
  savings_target: number;
  savings_rate: number;
  ai_persona: Persona;
  daily_food_budget: number;
  weekly_food_budget: number;
  people_count: number;
  dietary_goal: string;
  max_cook_minutes: number;
  preferred_foods: string[];
  disliked_foods: string[];
  theme: "light" | "dark";
}

export interface Category {
  id: string;
  user_id: string | null;
  name: string;
  type: TxnType;
  icon: string;
  color: string;
  is_default: boolean;
  created_at: string;
}

export interface Transaction {
  id: string;
  user_id: string;
  name: string;
  amount: number;
  type: TxnType;
  category_id: string;
  category_name?: string | null;
  wallet_id?: string | null;
  wallet_name?: string | null;
  transaction_date: string;
  note: string;
  source: string;
  status?: string;
  receipt_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TransactionList {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  total_income: number;
  total_expense: number;
}

export interface Budget {
  id: string;
  user_id: string;
  category_id: string | null;
  category_name: string | null;
  category_color: string | null;
  month: string;
  period_type?: string;
  start_date?: string | null;
  end_date?: string | null;
  amount: number;
  spent: number;
  remaining: number;
  percent: number;
  status: "ok" | "warning" | "critical" | "exceeded";
  warnings: number[];
  created_at: string;
}

export interface BudgetCompare {
  month: string;
  total_budget: number;
  total_spent: number;
  by_category: { category_id: string | null; name: string; budget: number; spent: number; remaining: number; percent: number }[];
}

export interface DashboardData {
  month: string;
  total_income: number;
  total_expense: number;
  balance: number;
  total_assets?: number;
  savings_rate: number;
  current_month_expense: number;
  previous_month: {
    month: string;
    income: number;
    expense: number;
    income_change_percent: number | null;
    expense_change_percent: number | null;
  };
  monthly_series: { month: string; income: number; expense: number }[];
  by_category: { category_id: string; name: string; color: string; amount: number; percent: number }[];
  top_categories: { category_id: string; name: string; color: string; amount: number; percent: number }[];
  wallets?: Wallet[];
  wallet_count?: number;
  wallet_totals_by_type?: Record<string, number>;
  savings_goals?: SavingsGoal[];
  food_budget?: FoodBudgetState;
  recent_transactions: {
    id: string;
    name: string;
    amount: number;
    type: TxnType;
    category_id: string;
    category_name: string;
    wallet_id?: string | null;
    wallet_name?: string | null;
    transaction_date: string;
    source: string;
  }[];
  budgets: Budget[];
  budget_alerts: Budget[];
  unread_alerts: number;
}

export interface ReportOverview {
  start_date: string;
  end_date: string;
  total_income: number;
  total_expense: number;
  balance: number;
  savings_rate: number;
  by_category: { category_id: string; name: string; color: string; amount: number; percent: number }[];
  daily: { date: string; income: number; expense: number }[];
  monthly: { month: string; income: number; expense: number }[];
  top_expenses: { id: string; name: string; amount: number; transaction_date: string; category_name: string }[];
}

export interface SavingsGoal {
  id: string;
  user_id: string;
  name: string;
  target_amount: number;
  current_amount: number;
  remaining: number;
  progress_percent: number;
  monthly_required: number | null;
  months_left: number | null;
  deadline: string | null;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface Alert {
  id: string;
  type: string;
  severity: "info" | "warning" | "danger";
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface AlertList {
  items: Alert[];
  total: number;
  unread: number;
}

export interface ReceiptItem {
  id: string;
  name: string;
  quantity: number;
  unit: string;
  unit_price: number;
  total_price: number;
}

export interface Receipt {
  id: string;
  user_id: string;
  store_name: string;
  purchase_date: string | null;
  total_amount: number | null;
  image_path: string;
  raw_text: string;
  ocr_engine: string;
  status: "pending" | "confirmed" | "discarded";
  warnings: string[];
  items: ReceiptItem[];
  created_at: string;
  updated_at: string;
}

export interface ReceiptScan {
  receipt: Receipt;
  extracted: {
    store_name: string;
    purchase_date: string | null;
    items: { name: string; quantity: number; unit: string; unit_price: number; total_price: number }[];
    total_amount: number | null;
  };
  warnings: string[];
  duplicate: boolean;
  ai_used: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  sources: { kind?: string; name?: string; recipe_id?: string; score?: number }[];
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface ChatReply {
  conversation_id: string;
  message: ChatMessage;
  persona: string;
  ai_available: boolean;
  fallback: boolean;
  intent?: string | null;
  action?: AIAction | null;
}

export interface AIAction {
  id: string;
  conversation_id: string;
  action_type: string;
  payload: Record<string, unknown>;
  preview: string;
  status: "pending" | "awaiting_info" | "confirmed" | "cancelled" | "failed";
  question: string;
  result: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AiStatus {
  ollama: {
    available: boolean;
    base_url: string;
    model: string;
    model_available: boolean;
    embed_model: string;
    embed_model_available: boolean;
    models?: string[];
    error?: string;
  };
  rag: {
    qdrant_available: boolean;
    qdrant_url: string;
    collection: string;
    local_vectors: number;
    embed_model: string;
    rag_enabled: boolean;
  };
  personas: { id: Persona; label: string; description: string }[];
}

export interface FoodProduct {
  id: string;
  name: string;
  unit: string;
  category: string;
  calories: number | null;
  protein: number | null;
  fat: number | null;
  carbs: number | null;
  description: string;
  latest_price: number | null;
  price_source: string | null;
  price_is_estimated: boolean;
  price_updated_at: string | null;
}

export interface RecipeIngredient {
  id: string;
  product_id: string | null;
  name: string;
  quantity: number;
  unit: string;
  note: string;
  unit_price: number | null;
  line_cost: number | null;
  price_is_estimated: boolean;
  price_source: string | null;
}

export interface Recipe {
  id: string;
  name: string;
  description: string;
  image_url: string;
  meal_type: MealType;
  cook_minutes: number;
  servings: number;
  instructions: string[];
  calories: number | null;
  protein: number | null;
  fat: number | null;
  carbs: number | null;
  tags: string[];
  ingredients: RecipeIngredient[];
  estimated_cost: number;
  cost_is_estimated: boolean;
  created_at: string;
  updated_at: string;
}

export interface MealPlanItem {
  id: string;
  day_date: string;
  meal_type: MealType;
  recipe_id: string | null;
  custom_name: string;
  name: string;
  servings: number;
  estimated_cost: number;
  cost_is_estimated: boolean;
  cook_minutes: number | null;
  image_url: string | null;
  notes: string;
  ingredients: { name: string; quantity: number; unit: string }[];
}

export interface MealPlan {
  id: string;
  title: string;
  start_date: string;
  days: number;
  people_count: number;
  budget: number | null;
  estimated_cost: number;
  budget_remaining: number | null;
  within_budget: boolean;
  status: string;
  notes: string;
  items: MealPlanItem[];
  food_budget?: FoodBudgetState | null;
  budget_warnings?: string[];
  created_at: string;
  updated_at: string;
}

export interface ShoppingItem {
  id: string;
  product_id: string | null;
  name: string;
  quantity: number;
  unit: string;
  estimated_price: number;
  price_is_estimated: boolean;
  is_checked: boolean;
  note: string;
}

export interface ShoppingList {
  id: string;
  user_id: string;
  meal_plan_id: string | null;
  title: string;
  status: string;
  estimated_total: number;
  items: ShoppingItem[];
  created_at: string;
  updated_at: string;
}

export interface ServiceStatus {
  ollama: AiStatus["ollama"];
  ocr: { paddle: boolean; tesseract: boolean; paddle_error?: string };
  rag: AiStatus["rag"];
}
