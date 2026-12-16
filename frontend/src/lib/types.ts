export type User = {
  id: number
  email: string
  name: string
  currency: string
  locale: string
  created_at: string
}

export type CategoryKind = 'expense' | 'income' | 'transfer'
export type Category = { id: number; name: string; kind: CategoryKind; color: string; icon: string }
export type Account = { id: number; name: string; type: string }
export type Rule = { id: number; pattern: string; match_type: 'contains' | 'starts_with' | 'regex'; priority: number; category: Category }

export type Transaction = {
  id: number
  transaction_date: string
  description: string
  merchant: string
  amount: number
  notes: string | null
  categorized_by: 'rule' | 'ai' | 'manual' | 'none'
  is_duplicate_candidate: boolean
  excluded: boolean
  category: Category | null
  account: Account | null
}

export type TransactionPage = { items: Transaction[]; total: number; page: number; page_size: number }

export type CategorySpend = { id: number | null; name: string; color: string; icon: string; amount: number; share: number; count: number }
export type BudgetStatus = { id: number; category_id: number; category: string; color: string; limit: number; spent: number; remaining: number; percent: number }
export type Anomaly = { id: number; date: string; merchant: string; amount: number; category: string; historical_average: number; z_score: number | null }

export type Overview = {
  month: string
  income: number
  expenses: number
  net: number
  savings_rate: number | null
  previous_month_expenses: number
  expense_change_percent: number | null
  transaction_count: number
  forecast_expenses: number | null
  category_spend: CategorySpend[]
  daily_spend: { day: number; amount: number; cumulative: number }[]
  top_merchants: { merchant: string; amount: number }[]
  budgets: BudgetStatus[]
  unusual_transactions: Anomaly[]
  duplicate_candidates: number
  uncategorized_count: number
  total_transactions: number
}

export type Trends = {
  months: string[]
  monthly: { month: string; income: number; expenses: number; net: number }[]
  categories: { name: string; color: string; total: number }[]
  category_series: ({ month: string } & Record<string, number | string>)[]
  averages: { income: number; expenses: number }
}

export type Subscription = {
  id: number
  merchant: string
  typical_amount: number
  cadence: 'weekly' | 'monthly' | 'quarterly' | 'annual'
  last_charge: string
  next_expected: string
  occurrence_count: number
  status: 'active' | 'inactive' | 'dismissed'
}
export type Goal = { id: number; name: string; target_amount: number; saved_amount: number; target_date: string | null; color: string; created_at: string }
export type Notification = { id: string; severity: 'danger' | 'warning' | 'info'; kind: string; title: string; body: string; link: string }

export type ColumnMapping = { date: string | null; description: string | null; amount: string | null; debit: string | null; credit: string | null; account: string | null }
export type ImportPreview = { columns: string[]; detected: ColumnMapping; sample_rows: Record<string, string>[]; row_count: number }
export type ImportResult = { batch_id: number | null; filename: string; rows_seen: number; imported: number; duplicates: number; zero_amount: number; invalid_rows: number; errors: { row: number; error: string }[] }
export type ImportBatch = { id: number; filename: string; rows_seen: number; imported: number; duplicates: number; invalid: number; created_at: string }
